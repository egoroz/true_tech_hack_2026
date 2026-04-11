import json
import signal
import logging
from dataclasses import dataclass
from typing import Any

from lupa import LuaRuntime  # type: ignore[import-untyped]

from src.core.config import settings

logger = logging.getLogger(__name__)

_UTILS_STUB = """
_utils = {
    array = {
        new = function() return {} end,
        markAsArray = function(arr) return arr end
    }
}
"""

_SANDBOX_LOCKDOWN = """
os = nil
io = nil
debug = nil
dofile = nil
loadfile = nil
load = nil
loadstring = nil
package = nil
rawget = nil
rawset = nil
rawequal = nil
rawlen = nil
collectgarbage = nil
getfenv = nil
setfenv = nil
getmetatable = nil
setmetatable = nil
module = nil
newproxy = nil
coroutine = nil
"""

_MAX_INSTRUCTIONS = 500_000


class SandboxTimeout(Exception):
    pass


@dataclass
class SandboxResult:
    success: bool
    result: Any = None
    error: str = ""
    output_matches: bool | None = None  # None if no expected_output provided


def _timeout_handler(signum: int, frame: Any) -> None:
    raise SandboxTimeout("Lua script exceeded timeout")


def _lua_table_to_python(obj: Any) -> Any:
    """Convert lupa Lua table to Python dict/list."""
    if obj is None:
        return None
    if isinstance(obj, (bool, int, float, str)):
        return obj
    try:
        # Check if it looks like an array (consecutive integer keys from 1)
        is_array = True
        max_key = 0
        count = 0
        for k in obj.keys():
            count += 1
            if not isinstance(k, (int, float)):
                is_array = False
                break
            ik = int(k)
            if ik > max_key:
                max_key = ik
        if is_array and count > 0 and max_key == count:
            return [_lua_table_to_python(obj[i]) for i in range(1, count + 1)]
        return {str(k): _lua_table_to_python(obj[k]) for k in obj.keys()}
    except (AttributeError, TypeError):
        return obj


def _escape_lua_string(val: str) -> str:
    escaped = (
        val.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\0", "")
    )
    return f'"{escaped}"'


def _build_init_script(mock_vars: dict) -> str:
    """Build Lua script that initializes wf.vars from Python dict."""
    parts = []

    # Helper to convert Python value to Lua literal
    def to_lua(val: Any) -> str:
        if val is None:
            return "nil"
        if isinstance(val, bool):
            return "true" if val else "false"
        if isinstance(val, (int, float)):
            return str(val)
        if isinstance(val, str):
            return _escape_lua_string(val)
        if isinstance(val, list):
            items = ", ".join(to_lua(v) for v in val)
            return "{" + items + "}"
        if isinstance(val, dict):
            items = ", ".join(
                f'[{_escape_lua_string(str(k))}] = {to_lua(v)}'
                for k, v in val.items()
            )
            return "{" + items + "}"
        return _escape_lua_string(str(val))

    # Build wf structure
    wf_data = mock_vars.get("wf", mock_vars)
    vars_data = wf_data.get("vars", {})
    init_vars_data = wf_data.get("initVariables", {})

    parts.append("wf = {}")
    parts.append(f"wf.vars = {to_lua(vars_data)}")
    if init_vars_data:
        parts.append(f"wf.initVariables = {to_lua(init_vars_data)}")
    else:
        parts.append("wf.initVariables = {}")

    parts.append(_UTILS_STUB)

    return "\n".join(parts)


def execute_in_sandbox(
    lua_code: str,
    mock_vars: dict | None = None,
    expected_output: Any = None,
    timeout_sec: int | None = None,
) -> SandboxResult:
    """
    Execute Lua code in an isolated lupa sandbox.

    Args:
        lua_code: Lua source code to execute
        mock_vars: Mock data for wf.vars / wf.initVariables
        expected_output: Expected return value (for comparison)
        timeout_sec: Max execution time in seconds

    Returns:
        SandboxResult with success status, result, and error info
    """
    if timeout_sec is None:
        timeout_sec = settings.sandbox_timeout_sec

    def _attr_filter(obj: Any, attr_name: str, is_setting: bool) -> str:
        if isinstance(attr_name, str) and attr_name.startswith("_"):
            raise AttributeError(f"Access to '{attr_name}' is forbidden")
        return attr_name

    lua = LuaRuntime(unpack_returned_tuples=True, attribute_filter=_attr_filter)

    try:
        # Set timeout (Unix only, graceful on Mac)
        old_handler = None
        try:
            old_handler = signal.signal(signal.SIGALRM, _timeout_handler)
            signal.alarm(timeout_sec)
        except (ValueError, AttributeError):
            pass  # Windows or non-main thread

        # Instruction count limit BEFORE lockdown (needs debug.sethook)
        lua.execute(f"""
            local _count = 0
            debug.sethook(function()
                _count = _count + 1
                if _count > {_MAX_INSTRUCTIONS} then
                    error("Instruction limit exceeded")
                end
            end, "", 1000)
        """)

        # Lockdown: remove dangerous globals before any user code runs
        lua.execute(_SANDBOX_LOCKDOWN)

        # Initialize environment
        if mock_vars:
            init_script = _build_init_script(mock_vars)
            lua.execute(init_script)
        else:
            lua.execute("wf = {vars = {}, initVariables = {}}")
            lua.execute(_UTILS_STUB)

        # Execute user code
        result = lua.execute(lua_code)

        # Cancel timeout
        try:
            signal.alarm(0)
            if old_handler is not None:
                signal.signal(signal.SIGALRM, old_handler)
        except (ValueError, AttributeError):
            pass

        # Convert Lua tables to Python
        py_result = _lua_table_to_python(result)

        # Compare with expected output
        output_matches = None
        if expected_output is not None:
            try:
                output_matches = json.dumps(py_result, sort_keys=True) == json.dumps(
                    expected_output, sort_keys=True
                )
            except (TypeError, ValueError):
                output_matches = str(py_result) == str(expected_output)

            if not output_matches:
                logger.warning(
                    "Sandbox: output mismatch. Expected=%s, Got=%s",
                    expected_output,
                    py_result,
                )

        logger.info("Sandbox: execution SUCCESS, result=%s", str(py_result)[:200])
        return SandboxResult(
            success=True,
            result=py_result,
            output_matches=output_matches,
        )

    except SandboxTimeout:
        logger.error("Sandbox: TIMEOUT after %ds", timeout_sec)
        return SandboxResult(success=False, error=f"Timeout: script exceeded {timeout_sec}s")

    except Exception as e:
        error_msg = str(e)
        logger.error("Sandbox: RUNTIME ERROR: %s", error_msg)
        return SandboxResult(success=False, error=f"Runtime error: {error_msg}")

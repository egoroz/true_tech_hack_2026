import re
import shutil
import logging
import tempfile
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)

_LUACHECK_BIN = shutil.which("luacheck")
# luac may be installed as `luac`, `luac5.5`, or `luac5.4` depending on distro
_LUAC_BIN = (
    shutil.which("luac")
    or shutil.which("luac5.5")
    or shutil.which("luac5.4")
)

_LUACHECK_ERROR_RE = re.compile(
    r"^\s*(.+?):(\d+):(\d+):\s*(.+)$", re.MULTILINE
)


def check_syntax(code: str) -> tuple[bool, list[str]]:
    """
    Check Lua code for syntax errors and common issues.

    Uses luacheck if available, falls back to luac -p (syntax only).

    Returns:
        (is_ok, errors) — True if no errors, list of error descriptions
    """
    if _LUACHECK_BIN:
        return _check_with_luacheck(code)
    if _LUAC_BIN:
        return _check_with_luac(code)

    logger.warning("Neither luacheck nor luac found, skipping syntax check")
    return True, []


def _check_with_luacheck(code: str) -> tuple[bool, list[str]]:
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".lua", delete=False, encoding="utf-8"
        ) as f:
            f.write(code)
            tmp_path = f.name
            
        result = subprocess.run(
            [
                _LUACHECK_BIN,
                tmp_path,
                "--globals", "wf", "_utils",
                "--ignore", "111", "112", "113", "131", "211", "212", "213",
                "--no-color",
                "--max-line-length", "300",
                "--no-unused-args",
                "--no-unused",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )

        errors = []
        for match in _LUACHECK_ERROR_RE.finditer(result.stdout):
            _, line_no, col_no, message = match.groups()
            if "(W" in message:
                continue
            errors.append(f"Line {line_no}:{col_no}: {message}")

        if result.returncode == 2 and not errors:
            for line in result.stdout.strip().split("\n"):
                line = line.strip()
                if line and "Total:" not in line and "Checking" not in line:
                    errors.append(line)

        is_ok = len(errors) == 0
        if not is_ok:
            logger.warning("Luacheck found %d errors: %s", len(errors), errors[:3])

        return is_ok, errors

    except subprocess.TimeoutExpired:
        logger.error("Luacheck timed out")
        return False, ["Luacheck timed out after 10s"]
    finally:
        if tmp_path:
            Path(tmp_path).unlink(missing_ok=True)

def _check_with_luac(code: str) -> tuple[bool, list[str]]:
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".lua", delete=False, encoding="utf-8"
        ) as f:
            f.write(code)
            tmp_path = f.name
        result = subprocess.run(
            [_LUAC_BIN, "-p", tmp_path],
            capture_output=True,
            text=True,
            timeout=10,
        )

        if result.returncode == 0:
            logger.debug("luac syntax check passed")
            return True, []

        errors = []
        for line in result.stderr.strip().split("\n"):
            line = line.strip()
            if line:
                cleaned = line.replace(tmp_path, "script.lua")
                errors.append(cleaned)

        logger.warning("luac found errors: %s", errors)
        return False, errors

    except subprocess.TimeoutExpired:
        logger.error("luac timed out")
        return False, ["luac timed out after 10s"]
    finally:
        if tmp_path:
            Path(tmp_path).unlink(missing_ok=True)

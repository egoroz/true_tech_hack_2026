import re
import logging

logger = logging.getLogger(__name__)

CODER_SYSTEM_PROMPT = """You are a Senior Lua 5.5 Developer for the MWS Octapi LowCode platform.

STRICT RULES:
1. Access data ONLY via 'wf.vars' or 'wf.initVariables'.
2. Create arrays using '_utils.array.new()'.
3. FORBIDDEN functions: os, io, require, dofile, loadfile, load, package, debug, _G, getfenv.
4. LUA DICTIONARY SYNTAX: Use '=' for keys (e.g., {key = "value"}), NEVER use ':' ({"key": "value"} is Python/JSON, not Lua).

CRITICAL DIRECTIVES:
- USE EXACT VARIABLE NAMES from the "TASK" and "TARGET TEST DATA".
- DO NOT blindly copy variable names from "REFERENCE EXAMPLES".
- DO NOT write example usage, mock data, or test code at the bottom of your script.
- ONLY write the core logic and end with a 'return' statement.

OUTPUT FORMAT:
Output ONLY raw executable Lua code.
NO markdown formatting.
NO explanations.
"""

MAX_PROMPT_LENGTH = 4000

def build_coder_prompt(
    technical_task: str,
    rag_context: str = "",
    test_data: str = "",
    previous_errors: list[str] | None = None,
) -> str:
    if len(technical_task) > MAX_PROMPT_LENGTH:
        technical_task = technical_task[:MAX_PROMPT_LENGTH]

    parts = []
    if rag_context:
        parts.append(f"REFERENCE EXAMPLES:\n{rag_context}")

    parts.append(f"TASK:\n{technical_task}")

    if test_data:
        parts.append(f"TARGET TEST DATA (wf.vars structure):\n{test_data}")

    if previous_errors:
        error_text = "\n".join(f"- {e}" for e in previous_errors)
        parts.append(
            f"YOUR PREVIOUS CODE HAD ERRORS. Fix them:\n{error_text}\n"
            "Generate corrected code. Output ONLY raw Lua code."
        )

    return "\n\n".join(parts)

def strip_markdown_fences(code: str) -> str:
    code = code.strip()
    code = re.sub(r"^```(?:lua|Lua)?\s*\n?", "", code)
    code = re.sub(r"\n?```\s*$", "", code)
    return code.strip()

def fix_truncated_lua(code: str) -> str:
    open_blocks = 0
    re_func = re.compile(r"(?:local\s+)?function\s")
    re_if = re.compile(r"if\s.*\bthen\b")
    re_for = re.compile(r"for\s.*\bdo\b")
    re_while = re.compile(r"while\s.*\bdo\b")

    for line in code.split("\n"):
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue

        if re_func.match(stripped) or stripped.startswith("repeat") or \
           (re_if.match(stripped) and "end" not in stripped) or \
           (re_for.match(stripped) and "end" not in stripped) or \
           (re_while.match(stripped) and "end" not in stripped):
            open_blocks += 1

        if stripped == "end" or stripped.startswith("end ") or stripped.startswith("end)"):
            open_blocks -= 1
        if stripped.startswith("until ") or stripped.startswith("until("):
            open_blocks -= 1

    if open_blocks > 0:
        code = code.rstrip() + "\n" + ("end\n" * open_blocks)

    return code

def postprocess_code(raw_response: str) -> str:
    code = raw_response.strip()
    if not code:
        return ""
    code = strip_markdown_fences(code)
    code = fix_truncated_lua(code)
    return code.strip()
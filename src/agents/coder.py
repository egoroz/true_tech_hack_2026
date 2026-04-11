import re
import logging

logger = logging.getLogger(__name__)

CODER_SYSTEM_PROMPT = """You are an expert Lua 5.5 developer for the MWS Octapi LowCode platform.

STRICT RULES YOU MUST FOLLOW:
1. ALL workflow variables are accessed via the "wf.vars" table. Example: wf.vars.emails, wf.vars.RESTbody.result
2. Variables passed at workflow start are in "wf.initVariables" table. Example: wf.initVariables.recallTime
3. NEVER use JsonPath syntax like $.wf.vars — use direct Lua table access only.
4. To create a NEW array, use: _utils.array.new()
5. To mark an existing table as array, use: _utils.array.markAsArray(arr)
6. FORBIDDEN functions (will cause security error): os, io, require, dofile, loadfile, load, package, debug
7. Allowed constructs: if/then/else/elseif/end, while/do/end, for/do/end, repeat/until, function/end
8. Allowed standard library: string.*, math.*, table.*, tonumber, tostring, type, pairs, ipairs, #, select, unpack
9. Always use "return" to output the result.
10. Use "local" for variables when possible.

OUTPUT FORMAT:
- Output ONLY raw Lua code
- Do NOT wrap in markdown code blocks (no ```lua)
- Do NOT add explanations, comments, or notes before/after the code
- Start IMMEDIATELY with Lua code (return, local, function, for, if, etc.)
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
        logger.warning("Prompt truncated to %d chars", MAX_PROMPT_LENGTH)

    parts = []

    if rag_context:
        parts.append(
            "Here are reference examples of correct Lua code for this platform:\n"
            + rag_context
        )

    parts.append(f"TASK:\n{technical_task}")

    if test_data:
        parts.append(f"TEST DATA (wf.vars structure):\n{test_data}")

    if previous_errors:
        error_text = "\n".join(f"- {e}" for e in previous_errors)
        parts.append(
            f"YOUR PREVIOUS CODE HAD ERRORS. Fix them:\n{error_text}\n"
            "Generate corrected code. Output ONLY raw Lua code."
        )

    return "\n\n".join(parts)


def strip_markdown_fences(code: str) -> str:
    """Remove ```lua ... ``` wrappers that LLMs love to add."""
    code = code.strip()
    # Remove opening fence: ```lua or ``` or ```Lua etc
    code = re.sub(r"^```(?:lua|Lua)?\s*\n?", "", code)
    # Remove closing fence
    code = re.sub(r"\n?```\s*$", "", code)
    return code.strip()


def strip_prose(code: str) -> str:
    """Remove common LLM prose before/after code."""
    lines = code.split("\n")

    # Find first line that looks like Lua code
    start = 0
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped and _is_lua_line(stripped):
            start = i
            break

    # Find last line that looks like Lua code
    end = len(lines)
    for i in range(len(lines) - 1, -1, -1):
        stripped = lines[i].strip()
        if stripped and _is_lua_line(stripped):
            end = i + 1
            break

    return "\n".join(lines[start:end])


def _is_lua_line(line: str) -> bool:
    """Heuristic: does this line look like Lua code?"""
    lua_starters = (
        "return", "local", "function", "if", "for", "while",
        "repeat", "end", "else", "elseif", "then", "do",
        "wf.", "_utils.", "table.", "string.", "math.",
        "result", "tonumber", "tostring", "type(",
        "--",  # lua comment
    )
    # Assignments like: x = ...
    if re.match(r"^[a-zA-Z_]\w*(?:\.[a-zA-Z_]\w*)*\s*=", line):
        return True
    # Table/function calls
    if re.match(r"^[a-zA-Z_]\w*(?:\.[a-zA-Z_]\w*)*\s*[(\[]", line):
        return True
    return line.startswith(lua_starters) or line == "}"


_RE_FUNCTION = re.compile(r"(?:local\s+)?function\s")
_RE_IF = re.compile(r"if\s.*\bthen\b")
_RE_FOR = re.compile(r"for\s.*\bdo\b")
_RE_WHILE = re.compile(r"while\s.*\bdo\b")


def fix_truncated_lua(code: str) -> str:
    """Add missing 'end' statements if code was truncated by num_predict limit."""
    open_blocks = 0

    for line in code.split("\n"):
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue

        if _RE_FUNCTION.match(stripped):
            open_blocks += 1
        if stripped.startswith("repeat"):
            open_blocks += 1
        if _RE_IF.match(stripped) and "end" not in stripped:
            open_blocks += 1
        if _RE_FOR.match(stripped) and "end" not in stripped:
            open_blocks += 1
        if _RE_WHILE.match(stripped) and "end" not in stripped:
            open_blocks += 1

        if stripped == "end" or stripped.startswith("end ") or stripped.startswith("end)"):
            open_blocks -= 1
        if stripped.startswith("until ") or stripped.startswith("until("):
            open_blocks -= 1

    if open_blocks > 0:
        logger.warning("Code truncated: adding %d missing 'end' statements", open_blocks)
        code = code.rstrip() + "\n" + ("end\n" * open_blocks)

    return code


def postprocess_code(raw_response: str) -> str:
    """Full post-processing pipeline for LLM output."""
    code = raw_response.strip()

    if not code:
        return ""

    code = strip_markdown_fences(code)
    code = strip_prose(code)
    code = fix_truncated_lua(code)

    return code.strip()

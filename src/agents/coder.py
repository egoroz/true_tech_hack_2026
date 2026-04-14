import re
import logging

logger = logging.getLogger(__name__)

CODER_SYSTEM_PROMPT = """You are a Lua 5.5 coder for MWS Octapi LowCode.

PLATFORM API:
- Data: wf.vars.X, wf.initVariables.X
- Arrays: _utils.array.new(), _utils.array.markAsArray(t)
- NO other _utils methods exist. Use table.insert(arr, val) to add elements.

ALLOWED: string.*(sub,find,match,gmatch,gsub,format,len,rep,reverse,upper,lower,byte,char), math.*(floor,ceil,abs,max,min,sqrt,huge,pi,fmod), table.*(insert,remove,sort,concat), tonumber, tostring, type, pairs, ipairs, #, select, unpack, pcall, next, assert

FORBIDDEN: os.*, io.*, require, dofile, loadfile, load, loadstring, package.*, debug.*, coroutine.*, rawset, rawget, setmetatable, getmetatable, _G, getfenv, setfenv
For timestamps/dates: compute manually with arithmetic. NEVER use os.time/os.date.

IMPORTANT: All data in wf.vars is ALREADY PARSED into Lua tables. Even if the task mentions "XML" or "JSON", the data is a table — access fields via dot notation (e.g. wf.vars.xmlData.Order.ID). NEVER use string.match/string.find to parse XML/JSON from wf.vars.

RULES:
1. Use EXACT variable names from TASK and TEST DATA with EXACT CASE (RESTbody ≠ restbody). Copy names character-by-character from TEST DATA.
2. No comments, no explanations, no mock data, no test code.
3. End with return statement. Keep code SHORT — you have only 256 output tokens.
4. Lua syntax: {key = "val"} not {"key": "val"}.

Output ONLY raw Lua code. No markdown. No backticks. Start immediately with code.
"""

MAX_PROMPT_LENGTH = 4000

def build_coder_prompt(
    technical_task: str,
    rag_context: str = "",
    test_data: str = "",
    previous_errors: list[str] | None = None,
    chat_history: str = "",
) -> str:
    if len(technical_task) > MAX_PROMPT_LENGTH:
        technical_task = technical_task[:MAX_PROMPT_LENGTH]

    parts = []
    if chat_history:
        parts.append(f"CONVERSATION HISTORY:\n{chat_history}")
    if rag_context:
        parts.append(f"REFERENCE EXAMPLES:\n{rag_context}")

    parts.append(f"TASK:\n{technical_task}")

    if test_data:
        parts.append(f"TARGET TEST DATA (wf.vars structure — use EXACT field names with correct case):\n{test_data}")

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

def is_truncated(code: str) -> bool:
    """Check if code appears to be truncated (cut off mid-generation)."""
    stripped = code.rstrip()
    if not stripped:
        return False
    last_line = stripped.split("\n")[-1].strip()
    # Obvious truncation signs
    if last_line.endswith((",", "(", "{", "=", "..", "+", "-", "*", "/", "and", "or", "not", "then", "do")):
        return True
    # Has no return statement at all
    has_return = any(line.strip().startswith("return") for line in stripped.split("\n"))
    # Count open blocks
    open_blocks = 0
    for line in stripped.split("\n"):
        s = line.strip()
        if not s or s.startswith("--"):
            continue
        if re.match(r"(?:local\s+)?function\s", s) or s.startswith("repeat"):
            open_blocks += 1
        if re.match(r"if\s.*\bthen\b", s) and "end" not in s:
            open_blocks += 1
        if re.match(r"for\s.*\bdo\b", s) and "end" not in s:
            open_blocks += 1
        if re.match(r"while\s.*\bdo\b", s) and "end" not in s:
            open_blocks += 1
        if s == "end" or s.startswith("end ") or s.startswith("end)"):
            open_blocks -= 1
        if s.startswith("until ") or s.startswith("until("):
            open_blocks -= 1
    if open_blocks > 2:
        return True
    if not has_return and open_blocks > 0:
        return True
    return False


CONTINUATION_SYSTEM_PROMPT = "You are completing a truncated Lua script. Continue EXACTLY from where it left off. Output ONLY the remaining Lua code. No repetition of existing code."


def build_continuation_prompt(code_so_far: str) -> str:
    last_lines = "\n".join(code_so_far.strip().split("\n")[-5:])
    return f"The script was cut off. Here are the last lines:\n```\n{last_lines}\n```\nContinue from here. Output ONLY the remaining code."


def postprocess_code(raw_response: str) -> str:
    code = raw_response.strip()
    if not code:
        return ""
    code = strip_markdown_fences(code)
    code = fix_truncated_lua(code)
    return code.strip()
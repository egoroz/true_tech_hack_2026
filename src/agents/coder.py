import re
import logging

from src.utils.context_limit import trim, fit_prompt_sections
from src.core.config import settings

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


TOO_LONG_HINT = (
    "Your previous code was TRUNCATED — output exceeded 256 tokens. "
    "Rewrite SHORTER: prefer single-letter loop variables, no extra functions, "
    "minimal whitespace. Inline everything possible. Output ONLY the raw Lua code."
)


def build_coder_prompt(
    technical_task: str,
    rag_context: str = "",
    test_data: str = "",
    previous_errors: list[str] | None = None,
    chat_history: str = "",
    previous_code: str = "",
) -> str:
    """Build the user-prompt for the coder, applying per-section and total-length caps."""

    sections: dict[str, str] = {}
    sections["chat_history"] = (
        f"CONVERSATION HISTORY:\n{trim(chat_history, settings.max_chat_history_chars)}"
        if chat_history else ""
    )
    sections["rag_context"] = (
        f"REFERENCE EXAMPLES:\n{trim(rag_context, settings.max_rag_context_chars)}"
        if rag_context else ""
    )
    sections["task"] = f"TASK:\n{trim(technical_task, settings.max_user_prompt_chars)}"
    sections["test_data"] = (
        f"TARGET TEST DATA (wf.vars structure — use EXACT field names with correct case):\n{trim(test_data, settings.max_test_data_chars)}"
        if test_data else ""
    )
    if previous_code and previous_errors:
        err_text = "\n".join(f"- {e}" for e in previous_errors)
        err_text = trim(err_text, settings.max_errors_chars)
        prev_code_trimmed = trim(previous_code, settings.max_test_data_chars)
        sections["previous_errors"] = (
            f"YOUR PREVIOUS CODE:\n{prev_code_trimmed}\n\n"
            f"ERRORS FROM REVIEWER:\n{err_text}\n"
            "Generate a CORRECTED version. Output ONLY raw Lua code."
        )
    elif previous_errors:
        err_text = trim("\n".join(f"- {e}" for e in previous_errors), settings.max_errors_chars)
        sections["previous_errors"] = (
            f"YOUR PREVIOUS CODE HAD ERRORS. Fix them:\n{err_text}\n"
            "Generate corrected code. Output ONLY raw Lua code."
        )
    else:
        sections["previous_errors"] = ""

    fitted = fit_prompt_sections(sections)
    return "\n\n".join(v for v in fitted.values() if v)


def strip_markdown_fences(code: str) -> str:
    code = code.strip()
    code = re.sub(r"^```(?:lua|Lua)?\s*\n?", "", code)
    code = re.sub(r"\n?```\s*$", "", code)
    return code.strip()


def is_truncated(code: str) -> bool:
    """Heuristic: did Ollama cut us off mid-output?"""
    stripped = code.rstrip()
    if not stripped:
        return True
    last_line = stripped.split("\n")[-1].strip()
    if last_line.endswith((",", "(", "{", "=", "..", "+", "-", "*", "/", "and", "or", "not", "then", "do")):
        return True
    has_return = any(line.strip().startswith("return") for line in stripped.split("\n"))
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
    if not has_return:
        return True
    return False


def postprocess_code(raw_response: str) -> str:
    """Light cleanup only — strip markdown fences. We DO NOT auto-close blocks
    or attempt continuation: if code is truncated, the reviewer will catch it
    via syntax check and ask for a shorter retry."""
    code = raw_response.strip()
    if not code:
        return ""
    return strip_markdown_fences(code).strip()

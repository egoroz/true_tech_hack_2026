import logging
from typing import Any, Callable, Awaitable
from src.utils.json_parser import parse_llm_json

logger = logging.getLogger(__name__)

ANALYST_SYSTEM_PROMPT = """You are a Business Analyst for MWS Octapi LowCode platform.
Analyze the user request and produce a Technical Task for the Coder.

RULES:
1. If the request specifies WHAT operation and on WHAT data — set clarification_needed=false.
2. Ask for clarification ONLY when the request uses vague verbs like "process", "handle", "work with" WITHOUT specifying the concrete operation (filter by what? transform how? which fields?).
3. If specific field names, concrete operations (sum, filter by X, sort, convert, validate), or clear logic are mentioned — that is enough, generate the task.
4. Include in the technical task: which wf.vars fields to use, what operation to perform, what to return.

OUTPUT (strict JSON only):
{"clarification_needed": false, "technical_task": "Write a Lua script that..."}
or
{"clarification_needed": true, "question": "..."}
"""

MAX_PROMPT_LENGTH = 4000

def parse_analyst_response(raw: str) -> dict[str, Any]:
    result = parse_llm_json(raw)
    if result is not None and "clarification_needed" in result:
        return result
    return {"clarification_needed": False, "technical_task": raw}

_SPECIFIC_ACTION_WORDS = {
    "sum", "calculate", "compute", "count", "get", "find", "return",
    "sort", "reverse", "remove", "delete", "clean", "clear",
    "convert", "transform", "extract", "format", "parse",
    "validate", "check", "verify", "merge", "combine", "join", "split",
    "increment", "decrement", "subtract", "multiply",
    "maximum", "minimum", "average", "factorial", "fibonacci",
}


def _has_clear_intent(prompt: str) -> bool:
    """Check if the prompt has enough specificity to skip clarification.
    Requires action words AND mentions of field/variable names."""
    words = set(prompt.lower().split())
    action_matches = words & _SPECIFIC_ACTION_WORDS
    if not action_matches:
        return False
    # Must have concrete details: field names, dot-notation, quotes, or numbers
    import re
    has_field_names = bool(re.search(r"['\"][\w]+['\"]|wf\.vars|\.\w+\.\w+|\bfield\b|\bcolumn\b|\barray\b.*\bfield\b", prompt.lower()))
    has_specific_details = len(prompt.split()) >= 10 or has_field_names
    return has_specific_details


async def run_analyst(
    user_prompt: str,
    context_data: dict[str, Any],
    llm_call: Callable[[str, str], Awaitable[str]],
    chat_history: str = "",
) -> dict[str, Any]:
    if not user_prompt or not user_prompt.strip():
        return {
            "clarification_needed": True,
            "question": "Please describe the Lua script you need.",
        }

    prompt = ""
    if chat_history:
        prompt += f"CONVERSATION HISTORY:\n{chat_history}\n\n"
    prompt += f"USER REQUEST:\n{user_prompt[:MAX_PROMPT_LENGTH]}\n\n"
    if context_data:
        import json
        ctx_str = json.dumps(context_data, ensure_ascii=False, indent=2)[:1500]
        prompt += f"PROVIDED CONTEXT DATA (wf.vars structure, already parsed as Lua tables — NOT raw strings):\n{ctx_str}\n"

    raw_response = await llm_call(ANALYST_SYSTEM_PROMPT, prompt)
    result = parse_analyst_response(raw_response)

    if result.get("clarification_needed"):
        # Override: if prompt has clear action words, don't ask for clarification
        if _has_clear_intent(user_prompt):
            task = result.get("technical_task") or user_prompt
            logger.info("Analyst: LLM wanted clarification but prompt has clear intent, overriding — %s", task[:100])
            return {"clarification_needed": False, "technical_task": f"Write a Lua script: {user_prompt}"}

        question = result.get("question", "Could you provide more details?")
        logger.info("Analyst: clarification needed — %s", question)
        return {"clarification_needed": True, "question": question}

    task = result.get("technical_task", user_prompt)
    logger.info("Analyst: task understood — %s", task[:100])
    return {"clarification_needed": False, "technical_task": task}

def build_clarification_code(question: str) -> str:
    safe_question = question.replace("--", "- -").replace("\n", "\n-- ")
    return (
        f"-- [SYSTEM CLARIFICATION]\n"
        f"-- {safe_question}\n"
        f"return nil"
    )
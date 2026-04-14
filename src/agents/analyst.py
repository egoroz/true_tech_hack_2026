import json
import logging
from typing import Any, Callable, Awaitable

from src.utils.json_parser import parse_llm_json
from src.utils.context_limit import trim
from src.core.config import settings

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


def parse_analyst_response(raw: str) -> dict[str, Any] | None:
    """Parse JSON from LLM. Returns None if parse fails (so caller can retry)."""
    result = parse_llm_json(raw)
    if result is not None and "clarification_needed" in result:
        return result
    return None


async def run_analyst(
    user_prompt: str,
    context_data: dict[str, Any],
    llm_call: Callable[[str, str], Awaitable[str]],
    chat_history: str = "",
) -> dict[str, Any]:
    """Run analyst with retries on parse error.

    On final failure: pass user_prompt straight through as the technical task
    (graceful fallback — don't block the pipeline).
    """
    if not user_prompt or not user_prompt.strip():
        return {
            "clarification_needed": True,
            "question": "Please describe the Lua script you need.",
        }

    user_prompt_trimmed = trim(user_prompt, settings.max_user_prompt_chars)
    chat_history_trimmed = trim(chat_history, settings.max_chat_history_chars)

    prompt = ""
    if chat_history_trimmed:
        prompt += f"CONVERSATION HISTORY:\n{chat_history_trimmed}\n\n"
    prompt += f"USER REQUEST:\n{user_prompt_trimmed}\n\n"
    if context_data:
        ctx_str = trim(json.dumps(context_data, ensure_ascii=False, indent=2), settings.max_context_data_chars)
        prompt += f"PROVIDED CONTEXT DATA (wf.vars structure, already parsed as Lua tables — NOT raw strings):\n{ctx_str}\n"

    last_error: Exception | None = None
    for attempt in range(settings.analyst_retries + 1):
        try:
            raw_response = await llm_call(ANALYST_SYSTEM_PROMPT, prompt)
            result = parse_analyst_response(raw_response)
            if result is not None:
                if result.get("clarification_needed"):
                    question = result.get("question", "Could you provide more details?")
                    logger.info("Analyst: clarification needed — %s", question)
                    return {"clarification_needed": True, "question": question}
                task = result.get("technical_task") or user_prompt
                logger.info("Analyst: task understood — %s", task[:100])
                return {"clarification_needed": False, "technical_task": task}
            logger.warning("Analyst: invalid JSON on attempt %d, retrying", attempt + 1)
        except Exception as e:
            last_error = e
            logger.warning("Analyst: LLM call failed on attempt %d: %s", attempt + 1, e)

    # Fallback: pass raw user prompt through as the task
    logger.error("Analyst: all %d retries exhausted (last error: %s) — passing user prompt through",
                 settings.analyst_retries + 1, last_error)
    return {"clarification_needed": False, "technical_task": user_prompt}


def build_clarification_code(question: str) -> str:
    safe_question = question.replace("--", "- -").replace("\n", "\n-- ")
    return (
        f"-- [SYSTEM CLARIFICATION]\n"
        f"-- {safe_question}\n"
        f"return nil"
    )

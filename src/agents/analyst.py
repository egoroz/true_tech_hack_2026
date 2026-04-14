import logging
from typing import Any, Callable, Awaitable
from src.utils.json_parser import parse_llm_json

logger = logging.getLogger(__name__)

ANALYST_SYSTEM_PROMPT = """You are a Senior Business Analyst for the MWS Octapi LowCode platform.
Your job: analyze the user's request and produce a clear Technical Task for the Coder.

DECISION RULES:
1. If the request is clear, set clarification_needed=false and write a detailed technical task.
2. If the request asks to "filter", "process", or "map" data BUT DOES NOT SPECIFY which fields, conditions, or logic to use, YOU MUST set clarification_needed=true and ask a specific question. Do not guess the logic if it's completely missing.

OUTPUT FORMAT (strict JSON, nothing else):
{"clarification_needed": false, "technical_task": "Write a Lua script that..."}
or
{"clarification_needed": true, "question": "What field should the array be filtered by?"}
"""

MAX_PROMPT_LENGTH = 4000

def parse_analyst_response(raw: str) -> dict[str, Any]:
    result = parse_llm_json(raw)
    if result is not None and "clarification_needed" in result:
        return result
    return {"clarification_needed": False, "technical_task": raw}

async def run_analyst(
    user_prompt: str,
    context_data: dict[str, Any],
    llm_call: Callable[[str, str], Awaitable[str]],
) -> dict[str, Any]:
    if not user_prompt or not user_prompt.strip():
        return {
            "clarification_needed": True,
            "question": "Please describe the Lua script you need.",
        }

    prompt = f"USER REQUEST:\n{user_prompt[:MAX_PROMPT_LENGTH]}\n\n"
    if context_data:
        prompt += f"PROVIDED CONTEXT DATA:\n{str(context_data)[:1000]}\n"

    raw_response = await llm_call(ANALYST_SYSTEM_PROMPT, prompt)
    result = parse_analyst_response(raw_response)

    if result.get("clarification_needed"):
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
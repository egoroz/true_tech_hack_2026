import json
import logging
from typing import Any, Callable, Awaitable

logger = logging.getLogger(__name__)

ANALYST_SYSTEM_PROMPT = """You are a Business Analyst for the MWS Octapi LowCode platform.

Your job: analyze the user's request and decide if there is enough information to write Lua code.

The platform uses Lua 5.5 scripts that work with:
- wf.vars.* — workflow variables (tables, arrays, strings, numbers)
- wf.initVariables.* — variables passed at workflow start
- _utils.array.new() — create new arrays
- Standard Lua: string.*, math.*, table.*, pairs, ipairs, tonumber, tostring

DECISION RULES:
1. If the request is clear enough to write code (even if simple), set clarification_needed=false
   and write a detailed technical task in English.
2. If critical information is missing (e.g., "filter an array" but no filter criteria,
   or "process data" with no data description), set clarification_needed=true
   and write a specific question.
3. ALWAYS try to proceed. Only ask for clarification when truly impossible to guess.
4. Simple requests like "get last email", "increment counter" do NOT need clarification.

OUTPUT FORMAT (strict JSON, nothing else):
{"clarification_needed": false, "technical_task": "Write a Lua script that..."}
or
{"clarification_needed": true, "question": "What field should the array be filtered by?"}
"""

MAX_PROMPT_LENGTH = 4000


def parse_analyst_response(raw: str) -> dict[str, Any]:
    """Parse JSON from LLM response, handling common formatting issues."""
    text = raw.strip()

    # Try direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Strip markdown fences
    if "```" in text:
        lines = text.split("\n")
        json_lines = []
        inside = False
        for line in lines:
            if line.strip().startswith("```"):
                inside = not inside
                continue
            if inside:
                json_lines.append(line)
        text = "\n".join(json_lines).strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

    # Try to find JSON object in text
    start = text.find("{")
    end = text.rfind("}") + 1
    if start >= 0 and end > start:
        try:
            return json.loads(text[start:end])
        except json.JSONDecodeError:
            pass

    logger.warning("Failed to parse analyst response as JSON: %s", text[:200])
    return {"clarification_needed": True, "question": "Could you rephrase your request?"}


async def run_analyst(
    user_prompt: str,
    llm_call: Callable[[str, str], Awaitable[str]],
) -> dict[str, Any]:
    """
    Analyze user prompt and decide if clarification is needed.

    Args:
        user_prompt: raw user request
        llm_call: async function(system_prompt, user_prompt) -> str

    Returns:
        {"clarification_needed": bool, "technical_task"?: str, "question"?: str}
    """
    if not user_prompt or not user_prompt.strip():
        return {
            "clarification_needed": True,
            "question": "Please describe the Lua script you need.",
        }

    prompt = user_prompt[:MAX_PROMPT_LENGTH]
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
    """Build a valid Lua response that asks for clarification."""
    safe_question = question.replace("--", "- -").replace("\n", "\n-- ")
    return (
        f"-- [SYSTEM CLARIFICATION]\n"
        f"-- {safe_question}\n"
        f"return nil"
    )

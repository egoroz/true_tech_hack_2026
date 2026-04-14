import logging
from typing import Any, Callable, Awaitable
from src.utils.json_parser import parse_llm_json
from src.utils.context_limit import trim
from src.core.config import settings

logger = logging.getLogger(__name__)

QA_PLANNER_SYSTEM_PROMPT = """You are a Lead QA Automation Engineer for the MWS Octapi LowCode platform.
Generate a test case to verify the Lua code.

CRITICAL RULES FOR JSON GENERATION:
1. Keep the mock data EXTREMELY minimal. Maximum 1 or 2 items in arrays.
2. DO NOT copy huge JSON structures from the reference context. Simplify them.
3. If you generate a large JSON, the system will crash. Keep it under 150 tokens.

OUTPUT FORMAT (strict JSON, nothing else):
{
  "input_mock": {
    "wf": {
      "vars": { ... }
    }
  },
  "expected_output": <expected return value>
}
"""


def parse_qa_response(raw: str) -> dict[str, Any] | None:
    return parse_llm_json(raw, required_key="input_mock")

async def run_qa_planner(
    technical_task: str,
    rag_context: str,
    llm_call: Callable[[str, str], Awaitable[str]],
) -> tuple[dict | None, Any]:
    if not technical_task or not technical_task.strip():
        return None, None

    prompt = f"TECHNICAL TASK:\n{trim(technical_task, settings.max_user_prompt_chars)}\n\n"
    if rag_context:
        prompt += f"REFERENCE CONTEXT:\n{trim(rag_context, settings.max_rag_context_chars)}\n"

    raw_response = await llm_call(QA_PLANNER_SYSTEM_PROMPT, prompt)
    result = parse_qa_response(raw_response)

    if result is None:
        logger.warning("QA Planner: could not generate test data, proceeding without")
        return None, Ellipsis

    input_mock = result.get("input_mock")
    expected_output = result.get("expected_output", Ellipsis)

    logger.info("QA Planner: generated mock successfully")
    return input_mock, expected_output
import logging
from typing import Any, Callable, Awaitable

from src.utils.json_parser import parse_llm_json

logger = logging.getLogger(__name__)

QA_PLANNER_SYSTEM_PROMPT = """You are a QA Engineer for the MWS Octapi LowCode platform.

Given a technical task for Lua code, generate a test case to verify the code works correctly.

The platform uses:
- wf.vars.* — workflow variables (the input data for scripts)
- wf.initVariables.* — variables passed at workflow start

Your job: create realistic mock input data AND the expected output that correct code should return.

RULES:
1. The mock data must match the wf.vars structure described in the task.
2. Use realistic values (real emails, names, numbers — not "test123").
3. The expected_output is what the Lua "return" statement should produce.
4. Keep mock data minimal but sufficient to test the logic.
5. If the task mentions wf.initVariables, put mock data there too.

OUTPUT FORMAT (strict JSON, nothing else):
{
  "input_mock": {
    "wf": {
      "vars": { ... },
      "initVariables": { ... }
    }
  },
  "expected_output": <expected return value>
}
"""

MAX_TASK_LENGTH = 3000


def parse_qa_response(raw: str) -> dict[str, Any] | None:
    """Parse JSON from QA Planner LLM response."""
    return parse_llm_json(raw, required_key="input_mock")


async def run_qa_planner(
    technical_task: str,
    llm_call: Callable[[str, str], Awaitable[str]],
) -> tuple[dict | None, Any]:
    """
    Generate test data for the given technical task.

    Args:
        technical_task: detailed task description from Analyst
        llm_call: async function(system_prompt, user_prompt) -> str

    Returns:
        (input_mock, expected_output) — or (None, None) if generation failed
    """
    if not technical_task or not technical_task.strip():
        return None, None

    prompt = f"Generate a test case for this task:\n\n{technical_task[:MAX_TASK_LENGTH]}"
    raw_response = await llm_call(QA_PLANNER_SYSTEM_PROMPT, prompt)
    result = parse_qa_response(raw_response)

    if result is None:
        logger.warning("QA Planner: could not generate test data, proceeding without")
        return None, None

    input_mock = result.get("input_mock")
    expected_output = result.get("expected_output")

    logger.info(
        "QA Planner: generated mock with %d keys, expected=%s",
        len(input_mock.get("wf", {}).get("vars", {})) if input_mock else 0,
        str(expected_output)[:100],
    )
    return input_mock, expected_output

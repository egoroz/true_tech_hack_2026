import pytest
from typing import Callable, Awaitable

@pytest.fixture
def mock_llm_factory():
    def _factory(responses: dict[str, str]) -> Callable[[str, str], Awaitable[str]]:
        async def mock_call(system_prompt: str, user_prompt: str) -> str:
            for key, response in responses.items():
                if key in system_prompt:
                    return response
            return ""
        return mock_call
    return _factory

@pytest.fixture
def base_mock_responses():
    return {
        "Senior Business Analyst": '{"clarification_needed": false, "technical_task": "Test task"}',
        "Lead QA Automation Engineer": '{"input_mock": {"wf": {"vars": {"x": 1}}}, "expected_output": 2}',
        "Senior Lua 5.5 Developer": "return wf.vars.x + 1"
    }
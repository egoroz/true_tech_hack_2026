import pytest
from src.pipeline.graph import build_pipeline


@pytest.mark.integration
@pytest.mark.asyncio
async def test_pipeline_clarification_flow(mock_llm_factory):
    responses = {
        "Business Analyst": '{"clarification_needed": true, "question": "What field?"}'
    }
    mock_llm = mock_llm_factory(responses)
    pipeline = build_pipeline(mock_llm)

    initial_state = {
        "user_prompt": "Filter array",
        "iterations_count": 0,
        "logic_iterations_count": 0,
        "all_errors": [],
    }
    result = await pipeline.ainvoke(initial_state)

    assert result["clarification_needed"] is True
    assert "-- [SYSTEM CLARIFICATION]" in result["final_code"]
    assert "What field?" in result["final_code"]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_pipeline_happy_path(mock_llm_factory, base_mock_responses):
    mock_llm = mock_llm_factory(base_mock_responses)
    pipeline = build_pipeline(mock_llm)

    initial_state = {
        "user_prompt": "Add 1 to x",
        "iterations_count": 0,
        "logic_iterations_count": 0,
        "all_errors": [],
    }
    result = await pipeline.ainvoke(initial_state)

    # Reviewer no longer increments iterations_count on SUCCESS
    assert result["final_code"] == "return wf.vars.x + 1"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_pipeline_retry_flow(mock_llm_factory, base_mock_responses):
    call_count = 0

    async def dynamic_mock_llm(system_prompt: str, user_prompt: str) -> str:
        nonlocal call_count
        if "Lua 5.5 coder" in system_prompt:
            call_count += 1
            if call_count == 1:
                return "os.execute('rm -rf /')"
            return "return wf.vars.x + 1"
        for key, response in base_mock_responses.items():
            if key in system_prompt:
                return response
        return ""

    pipeline = build_pipeline(dynamic_mock_llm)

    initial_state = {
        "user_prompt": "Add 1 to x",
        "iterations_count": 0,
        "logic_iterations_count": 0,
        "all_errors": [],
    }
    result = await pipeline.ainvoke(initial_state)

    # After security failure on iter=0 we retry — iter becomes 1, fix passes.
    assert result["iterations_count"] == 1
    assert len(result["all_errors"]) == 1
    assert "Security" in result["all_errors"][0]
    assert result["final_code"] == "return wf.vars.x + 1"

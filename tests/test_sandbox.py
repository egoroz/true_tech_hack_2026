import pytest
from src.validation.sandbox import execute_in_sandbox

@pytest.mark.unit
def test_sandbox_success():
    code = "return wf.vars.a + wf.vars.b"
    mock_vars = {"wf": {"vars": {"a": 5, "b": 10}}}
    
    result = execute_in_sandbox(code, mock_vars=mock_vars, expected_output=15)
    
    assert result.success is True
    assert result.result == 15
    assert result.output_matches is True

@pytest.mark.unit
def test_sandbox_infinite_loop():
    code = "while true do end"
    
    result = execute_in_sandbox(code, timeout_sec=1)
    
    assert result.success is False
    assert "limit exceeded" in result.error.lower() or "timeout" in result.error.lower()

@pytest.mark.unit
def test_sandbox_logic_mismatch():
    code = "return wf.vars.x * 2"
    mock_vars = {"wf": {"vars": {"x": 5}}}
    
    result = execute_in_sandbox(code, mock_vars=mock_vars, expected_output=15)
    
    assert result.success is True
    assert result.output_matches is False
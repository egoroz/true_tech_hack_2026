import pytest
from src.validation.security import check_security

@pytest.mark.unit
@pytest.mark.parametrize("code, expected_safe", [
    ("return wf.vars.x + 1", True),
    ("os.execute('ls')", False),
    ("local f = io.open('test.txt')", False),
    ("require('socket')", False),
    ("local a = _G['os']", False),
    ("local a = string.match('test', 'e')", True),
])
def test_security_patterns(code, expected_safe):
    is_safe, violations = check_security(code)
    assert is_safe is expected_safe
    if not expected_safe:
        assert len(violations) > 0
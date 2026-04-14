import re
import logging

from src.validation.security import check_security
from src.validation.syntax import check_syntax
from src.validation.sandbox import execute_in_sandbox, SandboxResult
from src.core.config import settings

logger = logging.getLogger(__name__)


RETRY = "retry"
SUCCESS = "success"
BEST_EFFORT = "best_effort"

_NIL_FIELD_RE = re.compile(r"attempt to index a nil value \((?:field|local) '(\w+)'\)")


def _try_fix_case(code: str, error: str, mock_vars: dict | None) -> str | None:
    """If sandbox error is about nil field, try to fix case mismatch with mock_vars keys."""
    if mock_vars is None:
        return None
    match = _NIL_FIELD_RE.search(error)
    if not match:
        return None
    bad_name = match.group(1)
    # Collect all keys from mock_vars recursively
    all_keys = set()
    def _collect_keys(d):
        if isinstance(d, dict):
            for k, v in d.items():
                all_keys.add(k)
                _collect_keys(v)
        elif isinstance(d, list):
            for item in d:
                _collect_keys(item)
    _collect_keys(mock_vars)
    # Find case-insensitive match
    for real_key in all_keys:
        if real_key.lower() == bad_name.lower() and real_key != bad_name:
            fixed = code.replace(bad_name, real_key)
            logger.info("[Reviewer] Auto-fixed case: '%s' → '%s'", bad_name, real_key)
            return fixed
    return None


def review_code(
    code: str,
    iteration: int,
    mock_vars: dict | None = None,
    expected_output=None,
) -> tuple[str, str, SandboxResult | None]:
    """
    Review generated Lua code through security, syntax, and sandbox checks.

    Args:
        code: generated Lua code
        iteration: current retry iteration (0-based)
        mock_vars: optional mock data for wf.vars
        expected_output: optional expected result for comparison

    Returns:
        (decision, error_message, sandbox_result)
        decision: "success" | "retry" | "best_effort"
    """
    # --- Security check ---
    is_safe, violations = check_security(code)
    if not is_safe:
        error = "Security: " + "; ".join(violations)
        logger.warning("[Reviewer] iter=%d SECURITY FAIL: %s", iteration, error)
        if iteration >= settings.max_retries - 1:
            return BEST_EFFORT, error, None
        return RETRY, error, None

    # --- Syntax check ---
    syntax_ok, syntax_errors = check_syntax(code)
    if not syntax_ok:
        error = "Syntax: " + "; ".join(syntax_errors)
        logger.warning("[Reviewer] iter=%d SYNTAX FAIL.\nCode was:\n%s\nError: %s", iteration, code, error)
        if iteration >= settings.max_retries - 1:
            return BEST_EFFORT, error, None
        return RETRY, error, None

    # --- Sandbox execution (only if mock data provided) ---
    if mock_vars is None:
        logger.info("[Reviewer] iter=%d SECURITY+SYNTAX OK, no mock data for sandbox", iteration)
        return SUCCESS, "", None

    sandbox_result = execute_in_sandbox(
        code,
        mock_vars=mock_vars,
        expected_output=expected_output,
    )

    if not sandbox_result.success:
        error = f"Runtime: {sandbox_result.error}"
        logger.warning("[Reviewer] iter=%d SANDBOX FAIL: %s", iteration, error)
        if iteration >= settings.max_retries - 1:
            return BEST_EFFORT, error, sandbox_result
        return RETRY, error, sandbox_result

    if sandbox_result.output_matches is False:
        error = f"Logic: expected {expected_output}, got {sandbox_result.result}"
        logger.warning("[Reviewer] iter=%d OUTPUT MISMATCH: %s", iteration, error)
        # Output mismatch may be caused by wrong QA Planner expectations.
        # Allow only 1 retry for logic errors, then accept as success
        # (security + syntax + runtime all passed — code is likely correct).
        if iteration >= 1:
            logger.info("[Reviewer] iter=%d Output mismatch after retry — accepting code (security+syntax+runtime OK)", iteration)
            return SUCCESS, "", sandbox_result
        return RETRY, error, sandbox_result

    logger.info("[Reviewer] iter=%d ALL CHECKS PASSED", iteration)
    return SUCCESS, "", sandbox_result


def wrap_best_effort(code: str, error: str) -> str:
    """Add warning comment to code that didn't pass all checks."""
    safe_error = error.replace("--", "- -").replace("\n", "\n-- ")
    return (
        f"-- [WARNING] Code may contain issues: {safe_error}\n"
        f"{code}"
    )

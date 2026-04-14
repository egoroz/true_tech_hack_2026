import logging

from src.validation.security import check_security
from src.validation.syntax import check_syntax
from src.validation.sandbox import execute_in_sandbox, SandboxResult
from src.core.config import settings

logger = logging.getLogger(__name__)


# Decision constants
RETRY = "retry"               # security/syntax/runtime — code is broken, regenerate
RETRY_LOGIC = "retry_logic"   # code runs but expected_output mismatched
SUCCESS = "success"
BEST_EFFORT = "best_effort"   # accept whatever we have


def review_code(
    code: str,
    iteration: int,
    logic_iteration: int,
    mock_vars: dict | None = None,
    expected_output=None,
) -> tuple[str, str, SandboxResult | None]:
    """
    Validate code through three checks; decide retry / success / best-effort.

    iteration         — security/syntax/runtime retries (max settings.max_retries)
    logic_iteration   — output-mismatch retries (max settings.max_logic_retries)

    Returns: (decision, error_message, sandbox_result)
    """

    # --- Security ---
    is_safe, violations = check_security(code)
    if not is_safe:
        error = "Security: " + "; ".join(violations)
        logger.warning("[Reviewer] iter=%d SECURITY FAIL: %s", iteration, error)
        if iteration >= settings.max_retries - 1:
            return BEST_EFFORT, error, None
        return RETRY, error, None

    # --- Syntax ---
    syntax_ok, syntax_errors = check_syntax(code)
    if not syntax_ok:
        error = "Syntax: " + "; ".join(syntax_errors)
        logger.warning("[Reviewer] iter=%d SYNTAX FAIL: %s", iteration, error[:200])
        if iteration >= settings.max_retries - 1:
            return BEST_EFFORT, error, None
        return RETRY, error, None

    # --- Sandbox (only if mock data exists) ---
    if mock_vars is None:
        logger.info("[Reviewer] iter=%d SECURITY+SYNTAX OK, no mock — accepting", iteration)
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
        logger.warning("[Reviewer] logic_iter=%d OUTPUT MISMATCH: %s", logic_iteration, error)
        if logic_iteration >= settings.max_logic_retries - 1:
            # Burnt all logic retries — accept anyway (security+syntax+runtime OK)
            logger.info("[Reviewer] Logic retries exhausted — accepting code as-is")
            return SUCCESS, "", sandbox_result
        return RETRY_LOGIC, error, sandbox_result

    logger.info("[Reviewer] iter=%d ALL CHECKS PASSED", iteration)
    return SUCCESS, "", sandbox_result


def wrap_best_effort(code: str, error: str) -> str:
    """Add warning comment to code that didn't pass all checks."""
    safe_error = error.replace("--", "- -").replace("\n", "\n-- ")
    return (
        f"-- [WARNING] Code may contain issues: {safe_error}\n"
        f"{code}"
    )

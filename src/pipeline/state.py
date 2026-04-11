from typing import TypedDict, Any


class AgentState(TypedDict, total=False):
    # Input
    user_prompt: str

    # Analyst output
    clarification_needed: bool
    clarification_question: str
    technical_task: str

    # RAG
    rag_context: str

    # QA Planner output
    test_input_mock: dict[str, Any]
    test_expected_output: Any

    # Coder output
    generated_code: str

    # Validation results
    security_ok: bool
    security_errors: list[str]
    syntax_ok: bool
    syntax_errors: list[str]
    sandbox_ok: bool
    sandbox_error: str
    sandbox_result: Any
    sandbox_output_matches: bool | None

    # Control flow
    iterations_count: int
    all_errors: list[str]

    # Final output
    final_code: str

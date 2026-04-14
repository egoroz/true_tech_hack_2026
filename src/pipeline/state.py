from typing import TypedDict, Any, List, Dict, Optional


class AgentState(TypedDict, total=False):
    user_prompt: str
    input_context: Optional[Dict[str, Any]]
    chat_history: str  # formatted conversation history

    clarification_needed: bool
    clarification_question: str
    technical_task: str

    rag_context: str

    test_input_mock: Dict[str, Any]
    test_expected_output: Any

    generated_code: str

    security_ok: bool
    security_errors: List[str]
    syntax_ok: bool
    syntax_errors: List[str]
    sandbox_ok: bool
    sandbox_error: str
    sandbox_result: Any
    sandbox_output_matches: Optional[bool]

    iterations_count: int
    all_errors: List[str]

    final_code: str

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

    generated_code: str        # latest code from coder (kept across retries)

    iterations_count: int      # security/syntax/runtime retries
    logic_iterations_count: int  # output-mismatch retries
    all_errors: List[str]

    final_code: str

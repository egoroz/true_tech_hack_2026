from typing import TypedDict, Any, Dict, List, Optional

class AgentState(TypedDict, total=False):
    user_prompt: str
    context_data: Dict[str, Any]
    clarification_needed: bool
    clarification_question: str
    technical_task: str
    rag_context: str
    test_input_mock: Dict[str, Any]
    test_expected_output: Any
    generated_code: str
    iterations_count: int
    all_errors: List[str]
    final_code: str
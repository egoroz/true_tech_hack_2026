from enum import Enum

class ReviewDecision(str, Enum):
    SUCCESS = "success"
    RETRY = "retry"
    BEST_EFFORT = "best_effort"

class NodeName(str, Enum):
    CACHE_CHECK = "cache_check"
    ANALYST = "analyst"
    RAG = "rag"
    QA_PLANNER = "qa_planner"
    CODER = "coder"
    REVIEW = "review"
    FORMATTER = "formatter"
    CACHE_STORE = "cache_store"

class MessageRole(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
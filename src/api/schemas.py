from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from src.core.enums import MessageRole

class ChatMessage(BaseModel):
    role: MessageRole
    content: str

class GenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=1)
    context: Optional[Dict[str, Any]] = None
    history: Optional[List[ChatMessage]] = Field(default_factory=list)

class GenerateResponse(BaseModel):
    code: str
    clarification_question: Optional[str] = None

class HealthResponse(BaseModel):
    status: str
    model: str
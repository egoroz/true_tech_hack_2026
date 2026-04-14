from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

class InteractionTurn(BaseModel):
    user_prompt: str
    user_context: Optional[Dict[str, Any]] = None
    assistant_response: str
    is_clarification: bool = False

class GenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=1)
    context: Optional[Dict[str, Any]] = None
    history: Optional[List[InteractionTurn]] = Field(default_factory=list)

class GenerateResponse(BaseModel):
    code: str
    clarification_question: Optional[str] = None

class HealthResponse(BaseModel):
    status: str
    model: str
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field


class GenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=1, description="Task description in natural language")
    context: Optional[Dict[str, Any]] = Field(None, description="Optional wf.vars context data")
    session_id: Optional[str] = Field(None, description="Session ID for multi-turn conversation. Omit to use the last active session.")


class GenerateResponse(BaseModel):
    code: str = Field(..., description="Generated Lua code")
    session_id: str = Field(..., description="Session ID — pass back to continue the conversation")


class HealthResponse(BaseModel):
    status: str
    model: str

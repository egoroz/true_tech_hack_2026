from typing import Optional, Dict, Any
from pydantic import BaseModel, Field

class GenerateRequest(BaseModel):
    prompt: str
    context_data: Optional[Dict[str, Any]] = Field(default_factory=dict)

class GenerateResponse(BaseModel):
    code: str

class HealthResponse(BaseModel):
    status: str
    model: str
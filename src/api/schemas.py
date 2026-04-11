from pydantic import BaseModel

class GenerateRequest(BaseModel):
    prompt: str

class GenerateResponse(BaseModel):
    code: str

class HealthResponse(BaseModel):
    status: str
    model: str
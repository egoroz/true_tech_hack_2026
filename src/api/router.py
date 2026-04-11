from fastapi import APIRouter
from src.api.schemas import GenerateRequest, GenerateResponse, HealthResponse
from src.llm.client import generate
from src.core.config import settings
from src.core.logger import logger

router = APIRouter()

@router.get("/health", response_model=HealthResponse)
async def health_check():
    logger.info("Health check requested")
    return HealthResponse(status="ok", model=settings.model_name)

@router.post("/generate", response_model=GenerateResponse)
async def generate_code(request: GenerateRequest):
    logger.info(f"Generation requested. Prompt length: {len(request.prompt)}")
    system_prompt = "You are an expert Lua developer for MWS Octapi. Output ONLY raw Lua code."
    result = await generate(system_prompt, request.prompt)
    logger.info("Generation completed successfully")
    return GenerateResponse(code=result)
from fastapi import APIRouter, HTTPException
from src.api.schemas import GenerateRequest, GenerateResponse, HealthResponse
from src.pipeline.graph import build_pipeline
from src.llm.client import generate as llm_call
from src.core.config import settings
from src.core.logger import logger

router = APIRouter()
pipeline = build_pipeline(llm_call)

@router.get("/health", response_model=HealthResponse)
async def health_check():
    return HealthResponse(status="ok", model=settings.model_name)

@router.post("/generate", response_model=GenerateResponse)
async def generate_code(request: GenerateRequest):
    logger.info(f"Pipeline execution started. Prompt: {request.prompt[:50]}...")
    
    try:
        initial_state = {
            "user_prompt": request.prompt,
            "iterations_count": 0,
            "all_errors": []
        }
        
        result = await pipeline.ainvoke(initial_state)
        
        if not result.get("final_code"):
            raise HTTPException(status_code=500, detail="Failed to generate code")
            
        return GenerateResponse(code=result["final_code"])
        
    except Exception as e:
        logger.error(f"Pipeline error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
from fastapi import APIRouter, HTTPException
from src.api.schemas import GenerateRequest, GenerateResponse, HealthResponse
from src.pipeline.graph import build_pipeline
from src.llm.client import generate as llm_call
from src.core.config import settings

router = APIRouter()
pipeline = build_pipeline(llm_call)

@router.get("/health", response_model=HealthResponse)
async def health_check():
    return HealthResponse(status="ok", model=settings.model_name)

@router.post("/generate", response_model=GenerateResponse)
async def generate_code(request: GenerateRequest):
    try:
        initial_state = {
            "user_prompt": request.prompt,
            "context_data": request.context_data,
            "iterations_count": 0,
            "all_errors": []
        }
        
        result = await pipeline.ainvoke(initial_state)
        
        if result.get("clarification_needed"):
            question = result.get("clarification_question", "Please provide more details.")
            formatted_code = f"-- [SYSTEM CLARIFICATION]\n-- {question}\nreturn nil"
            return GenerateResponse(code=formatted_code)
            
        if not result.get("final_code"):
            return GenerateResponse(code="-- [ERROR] Failed to generate valid code.\nreturn nil")
            
        return GenerateResponse(code=result["final_code"])
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
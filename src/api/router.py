from fastapi import APIRouter, HTTPException
from src.api.schemas import GenerateRequest, GenerateResponse, HealthResponse
from src.api.sessions import SessionStore, Turn
from src.pipeline.graph import build_pipeline
from src.llm.client import generate as llm_call
from src.core.config import settings

router = APIRouter()
pipeline = build_pipeline(llm_call)
sessions = SessionStore()


@router.get("/health", response_model=HealthResponse)
async def health_check():
    return HealthResponse(status="ok", model=settings.model_name)


@router.post("/generate", response_model=GenerateResponse)
async def generate_code(request: GenerateRequest):
    try:
        session = sessions.get_or_create(request.session_id)

        initial_state = {
            "user_prompt": request.prompt,
            "input_context": request.context,
            "chat_history": session.format_history_for_prompt(),
            "iterations_count": 0,
            "logic_iterations_count": 0,
            "all_errors": [],
        }

        result = await pipeline.ainvoke(initial_state)

        is_clarification = bool(result.get("clarification_needed"))
        if is_clarification:
            question = result.get("clarification_question", "Please provide more details.")
            code = f"-- [SYSTEM CLARIFICATION]\n-- {question}\nreturn nil"
        elif not result.get("final_code"):
            code = "-- [ERROR] Failed to generate valid code.\nreturn nil"
        else:
            code = result["final_code"]

        session.add_turn(Turn(
            user_prompt=request.prompt,
            user_context=request.context,
            assistant_code=code,
            is_clarification=is_clarification,
        ))

        return GenerateResponse(code=code, session_id=session.id)

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

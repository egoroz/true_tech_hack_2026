import httpx
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from src.api.router import router
from src.core.exceptions import LocalScriptBaseException
from src.core.config import settings
from src.core.logger import logger


async def _warmup_model() -> None:
    """Send a tiny request to Ollama so the model is loaded into VRAM before first real request."""
    url = f"{settings.ollama_url}/api/chat"
    payload = {
        "model": settings.model_name,
        "messages": [{"role": "user", "content": "return 1"}],
        "options": {"num_predict": 4},
        "stream": False,
        "keep_alive": "1h",
    }
    for attempt in range(30):
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                resp = await client.post(url, json=payload)
                resp.raise_for_status()
                logger.info("Model warmup complete — %s is ready", settings.model_name)
                return
        except Exception as e:
            logger.warning("Warmup attempt %d failed: %s — retrying in 3s", attempt + 1, e)
            await asyncio.sleep(3)
    logger.error("Model warmup failed after 30 attempts")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await _warmup_model()
    yield


app = FastAPI(title="LocalScript API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)

@app.exception_handler(LocalScriptBaseException)
async def localscript_exception_handler(request: Request, exc: LocalScriptBaseException):
    logger.error(f"Application error: {str(exc)}")
    return JSONResponse(
        status_code=503,
        content={"detail": str(exc)},
    )

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled error: {str(exc)}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )
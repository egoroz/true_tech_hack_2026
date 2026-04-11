import httpx
import asyncio
from src.core.config import settings
from src.core.logger import logger
from src.core.exceptions import LLMConnectionError, LLMGenerationError

async def generate(system_prompt: str, user_prompt: str) -> str:
    payload = {
        "model": settings.model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        "options": {
            "num_ctx": settings.num_ctx,
            "num_predict": settings.num_predict,
            "temperature": settings.temperature,
            # "batch": 1
        },
        "stream": False
    }

    async with httpx.AsyncClient(timeout=120.0) as client:
        for attempt in range(settings.max_retries):
            try:
                logger.info(f"Sending request to LLM. Attempt {attempt + 1}/{settings.max_retries}")
                response = await client.post(f"{settings.ollama_url}/api/chat", json=payload)
                response.raise_for_status()
                data = response.json()
                return data.get("message", {}).get("content", "")
            except (httpx.RequestError, httpx.HTTPStatusError) as e:
                logger.warning(f"LLM request failed: {str(e)}")
                if attempt == settings.max_retries - 1:
                    logger.error("Max retries reached. LLM connection failed.")
                    raise LLMConnectionError(f"Failed to connect to Ollama: {str(e)}")
                await asyncio.sleep(2 ** attempt)
    
    raise LLMGenerationError("Unexpected error during generation")
import httpx
import asyncio
from typing import Optional
from src.core.config import settings
from src.core.exceptions import LLMConnectionError, LLMGenerationError

async def generate(
    system_prompt: str, 
    user_prompt: str, 
    json_format: bool = False,
    temperature: Optional[float] = None
) -> str:
    current_temp = temperature if temperature is not None else settings.temperature
    
    payload = {
        "model": settings.model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        "options": {
            "num_ctx": settings.num_ctx,
            "num_predict": settings.num_predict,
            "temperature": current_temp,
            # "batch": 1
        },
        "stream": False,
        "keep_alive": "1h"
    }

    if json_format:
        payload["format"] = "json"

    async with httpx.AsyncClient(timeout=120.0) as client:
        for attempt in range(settings.max_retries):
            try:
                response = await client.post(f"{settings.ollama_url}/api/chat", json=payload)
                response.raise_for_status()
                data = response.json()
                return data.get("message", {}).get("content", "")
            except (httpx.RequestError, httpx.HTTPStatusError) as e:
                if attempt == settings.max_retries - 1:
                    raise LLMConnectionError(str(e))
                await asyncio.sleep(2 ** attempt)
    
    raise LLMGenerationError()
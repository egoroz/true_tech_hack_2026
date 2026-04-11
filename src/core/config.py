from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    ollama_url: str = "http://localhost:11434"
    model_name: str = "qwen2.5-coder:7b-instruct-q4_K_M"
    num_ctx: int = 4096
    num_predict: int = 256
    temperature: float = 0.1
    max_retries: int = 3
    sandbox_timeout_sec: int = 5

settings = Settings()
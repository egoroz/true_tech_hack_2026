from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field

class Settings(BaseSettings):
    api_host: str = Field(default="0.0.0.0", env="API_HOST")
    api_port: int = Field(default=8080, env="API_PORT")
    
    ollama_url: str = Field(default="http://localhost:11434", env="OLLAMA_URL")
    model_name: str = Field(default="qwen2.5-coder:7b-instruct-q4_K_M", env="MODEL_NAME")
    
    num_ctx: int = 4096
    num_predict: int = 256
    temperature: float = 0.1
    batch: int = 1
    
    max_retries: int = 3
    sandbox_timeout_sec: int = 5

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

settings = Settings()
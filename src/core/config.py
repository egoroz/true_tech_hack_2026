from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    ollama_url: str
    model_name: str
    num_ctx: int
    num_predict: int
    temperature: float
    max_retries: int
    sandbox_timeout_sec: int
    api_port: int
    api_host: str
    ollama_port: int
    ollama_host_port: int

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

settings = Settings()
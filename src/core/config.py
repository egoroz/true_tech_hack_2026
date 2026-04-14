from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Ollama / LLM
    ollama_url: str
    model_name: str
    num_ctx: int
    num_predict: int
    temperature: float

    # Pipeline retries
    max_retries: int = 3                # general security/syntax/runtime retries
    max_logic_retries: int = 3          # output-mismatch retries (was 1, now 3)
    analyst_retries: int = 2            # analyst LLM retries on parse error

    # Sandbox
    sandbox_timeout_sec: int = 10

    # Sessions (FIFO queue per server)
    max_sessions: int = 10              # FIFO, drop oldest when exceeded
    max_history_turns: int = 5          # last N turns shown to agents

    # RAG
    rag_top_k: int = 2

    # Prompt / context limits (to prevent context overflow)
    max_user_prompt_chars: int = 4000
    max_context_data_chars: int = 1500
    max_test_data_chars: int = 1500
    max_rag_context_chars: int = 2000
    max_chat_history_chars: int = 1500
    max_errors_chars: int = 800
    max_total_prompt_chars: int = 12000  # hard cap for entire user-prompt sent to LLM

    # API
    api_port: int
    api_host: str
    ollama_port: int
    ollama_host_port: int

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()

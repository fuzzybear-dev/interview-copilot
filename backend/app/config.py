from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    llm_base_url: str = "http://localhost:11434/v1"
    llm_api_key: str = "ollama"
    answer_model: str = "qwen3:8b"
    classifier_model: str = "qwen3:4b"
    profile_model: str = "qwen3:8b"
    # "none" disables model thinking (needed for Qwen3 on Ollama); set empty if your server rejects it
    llm_reasoning_effort: str = "none"

    whisper_model: str = "small"
    whisper_device: str = "auto"
    whisper_compute_type: str = "int8"
    whisper_language: str = "en"

    embed_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    profile_path: str = "data/profile.json"

    # Browser origins allowed to call the API and open the WebSocket (comma separated)
    allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    min_silence_ms: int = 700
    speaker_threshold: float = 0.75


@lru_cache
def get_settings() -> Settings:
    return Settings()

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    app_name: str = "Avero"
    environment: str = "development"
    debug: bool = True

    database_url: str = "sqlite:///data/database/avero.db"

    log_level: str = "INFO"
    log_file: str = "logs/avero.log"

    model_name: str = ""
    embedding_model: str = ""

    # Hosted OpenAI-compatible chat model (FAQ chatbot).
    model_base_url: str = "https://api.openai.com/v1"
    model_api_key: str = ""
    model_id: str = ""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
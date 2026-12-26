from pathlib import Path
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "NEXA AI"
    ENVIRONMENT: str = "development"
    SECRET_KEY: str = "nexa-ai-dev-secret-key-please-change-in-production-2026"
    DATABASE_URL: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'nexa.db').as_posix()}"
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    OPENAI_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    TAVILY_API_KEY: str = ""

    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    RATE_LIMIT_PER_MINUTE: int = 60
    MAX_UPLOAD_MB: int = 25
    ALLOW_REGISTRATION: bool = True
    SANDBOX_TIMEOUT_SECONDS: int = 6

    DATA_DIR: Path = BACKEND_DIR / "data"
    UPLOAD_DIR: Path = BACKEND_DIR / "data" / "uploads"
    GENERATED_DIR: Path = BACKEND_DIR / "data" / "generated"

    @property
    def normalized_database_url(self) -> str:
        url = self.DATABASE_URL.strip()
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql://", 1)
        return url

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]
        return origins or ["http://localhost:3000"]


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

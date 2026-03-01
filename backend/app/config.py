from pydantic_settings import BaseSettings
from functools import lru_cache

class Settings(BaseSettings):
    APP_ENV: str = "development"
    DEBUG: bool = False
    ALLOWED_ORIGINS: list[str] = ["http://localhost:3000"]
    SECRET_KEY: str
    DATABASE_URL: str
    REDIS_URL: str
    JWT_SECRET_KEY: str
    JWT_ACCESS_TOKEN_EXPIRES: int = 900
    JWT_REFRESH_TOKEN_EXPIRES: int = 604800
    ANTHROPIC_API_KEY: str
    RESEND_API_KEY: str = ""  # optional — email_send tool
    CHROMA_HOST: str = "chromadb"
    CHROMA_PORT: int = 8000
    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""
    STRIPE_SUCCESS_URL: str = "http://localhost:3000/settings/billing?checkout=success"
    STRIPE_CANCEL_URL: str = "http://localhost:3000/settings/billing?checkout=cancel"

    class Config:
        env_file = ("../.env", ".env")  # project root (local) hoặc workdir (Docker)
        extra = "ignore"

@lru_cache()
def get_settings() -> Settings:
    return Settings()

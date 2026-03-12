from pydantic import field_validator
from pydantic_settings import BaseSettings
from functools import lru_cache


_MIN_SECRET_LENGTH = 32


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
    OPENAI_API_KEY: str = ""  # optional — OpenAI models
    GOOGLE_API_KEY: str = ""  # optional — Google Gemini models
    RESEND_API_KEY: str = ""  # optional — email_send tool
    CHROMA_HOST: str = "chromadb"
    CHROMA_PORT: int = 8000
    FRONTEND_URL: str = "http://localhost:3000"
    VERIFICATION_TOKEN_EXPIRES: int = 86400  # 24 hours
    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""
    STRIPE_PRO_PRICE_ID: str = ""
    STRIPE_BUSINESS_PRICE_ID: str = ""
    TRUSTED_PROXIES: list[str] = ["127.0.0.1", "::1"]
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GITHUB_CLIENT_ID: str = ""
    GITHUB_CLIENT_SECRET: str = ""

    # File uploads
    UPLOAD_DIR: str = "/data/uploads"
    UPLOAD_MAX_FILE_SIZE_MB: int = 10
    UPLOAD_MAX_FILES_PER_RUN: int = 5
    UPLOAD_ALLOWED_TYPES: list[str] = [
        "application/pdf",
        "text/plain",
        "text/csv",
        "text/markdown",
        "image/png",
        "image/jpeg",
        "image/webp",
    ]

    @field_validator("SECRET_KEY", "JWT_SECRET_KEY")
    @classmethod
    def secrets_must_be_strong(cls, v: str, info) -> str:
        if len(v) < _MIN_SECRET_LENGTH:
            raise ValueError(
                f"{info.field_name} must be at least {_MIN_SECRET_LENGTH} characters. "
                f"Generate with: openssl rand -hex 32"
            )
        return v

    @field_validator("DEBUG")
    @classmethod
    def no_debug_in_production(cls, v: bool, info) -> bool:
        # Validated after APP_ENV is set — access via info.data
        if v and info.data.get("APP_ENV") == "production":
            raise ValueError("DEBUG must be False in production")
        return v

    class Config:
        env_file = ("../.env", ".env")  # project root (local) hoặc workdir (Docker)
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    return Settings()

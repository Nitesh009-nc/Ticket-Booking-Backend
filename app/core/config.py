from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "EventFlow API"
    APP_ENV: str = "development"
    DEBUG: bool = False

    DATABASE_URL: str
    REDIS_URL: str

    JWT_SECRET: str = Field(min_length=32)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    RESERVATION_HOLD_MINUTES: int = 10
    MAX_TICKETS_PER_RESERVATION: int = 10

    RATE_LIMIT_RESERVE_PER_MINUTE: int = 5
    EXPIRY_JOB_INTERVAL_SECONDS: int = 30
    EXPIRY_BATCH_SIZE: int = 100
    CACHE_TTL_SECONDS: int = 60
    IDEMPOTENCY_TTL_HOURS: int = 24

    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20

    RESERVATION_USE_ROW_LOCK: bool = False

    CORS_ORIGINS: str = "http://localhost:3000"

    @property
    def cors_origins_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.CORS_ORIGINS.split(",")
            if origin.strip()
        ]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

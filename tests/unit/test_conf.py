from app.core.config import Settings


def test_cors_origins_are_parsed():
    settings = Settings(
        _env_file=None,
        DATABASE_URL="postgresql+asyncpg://app:app@localhost/tickets",
        REDIS_URL="redis://localhost:6379/0",
        JWT_SECRET="x" * 48,
        CORS_ORIGINS="http://localhost:3000, http://localhost:5173",
    )

    assert settings.cors_origins_list == [
        "http://localhost:3000",
        "http://localhost:5173",
    ]


def test_default_reservation_configuration(monkeypatch):
    monkeypatch.delenv("APP_NAME", raising=False)
    settings = Settings(
        _env_file=None,
        DATABASE_URL="postgresql+asyncpg://app:app@localhost/tickets",
        REDIS_URL="redis://localhost:6379/0",
        JWT_SECRET="x" * 48,
    )

    assert settings.APP_NAME == "EventFlow API"
    assert settings.RESERVATION_HOLD_MINUTES == 10
    assert settings.MAX_TICKETS_PER_RESERVATION == 10
    assert settings.RESERVATION_USE_ROW_LOCK is False
    assert settings.IDEMPOTENCY_TTL_HOURS == 24

import os
from functools import lru_cache


class Settings:
    def __init__(self) -> None:
        self.app_name: str = os.getenv("APP_NAME", "AetherOps AI Observability API")
        self.app_version: str = os.getenv("APP_VERSION", "1.3.0")
        self.database_url: str = os.getenv("DATABASE_URL", "sqlite:///./observability.db")
        raw_origins = os.getenv("CORS_ORIGINS", "http://localhost:5173")
        self.cors_origins: list[str] = [o.strip() for o in raw_origins.split(",") if o.strip()]
        if "http://127.0.0.1:5173" not in self.cors_origins:
            self.cors_origins.append("http://127.0.0.1:5173")

        self.ai_base_url: str = os.getenv("AI_BASE_URL", "").rstrip("/")
        self.ai_api_key: str = os.getenv("AI_API_KEY", "")
        self.ai_model: str = os.getenv("AI_MODEL", "gpt-4o-mini")

        raw_keys = os.getenv("INGEST_API_KEYS", "")
        self.ingest_api_keys: set[str] = {k.strip() for k in raw_keys.split(",") if k.strip()}
        self.redact_pii: bool = os.getenv("REDACT_PII", "true").lower() in ("1", "true", "yes")
        self.db_pool_size: int = int(os.getenv("DB_POOL_SIZE", "10"))
        self.db_max_overflow: int = int(os.getenv("DB_MAX_OVERFLOW", "20"))

        # Auth & Security (Phase 2)
        self.auth_required: bool = os.getenv("AUTH_REQUIRED", "false").lower() in ("1", "true", "yes")
        self.jwt_secret: str = os.getenv("JWT_SECRET", "dev-only-change-in-production-aetherops-secret-key-32bytes")
        self.jwt_algorithm: str = os.getenv("JWT_ALGORITHM", "HS256")
        self.access_token_expire_minutes: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
        self.refresh_token_expire_days: int = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "14"))

        # Google OAuth / OIDC
        self.google_client_id: str = os.getenv("GOOGLE_CLIENT_ID", "")
        self.google_client_secret: str = os.getenv("GOOGLE_CLIENT_SECRET", "")
        self.google_redirect_uri: str = os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:5173/auth/callback")

        # Redis Queue & Rate Limiting (Phase 3)
        self.redis_url: str = os.getenv("REDIS_URL", "")
        self.queue_max_depth: int = int(os.getenv("QUEUE_MAX_DEPTH", "10000"))
        self.queue_max_retries: int = int(os.getenv("QUEUE_MAX_RETRIES", "3"))
        self.rate_limit_per_minute: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "600"))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

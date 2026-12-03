from fastapi import APIRouter
from sqlalchemy import text
from app.core.config import get_settings
from app.core.database import engine

router = APIRouter(tags=["Health"])


@router.get("/")
def root():
    settings = get_settings()
    return {
        "status": "ok",
        "service": "aetherops-api",
        "version": settings.app_version,
        "health": "/health",
        "docs": "/docs",
    }


@router.get("/health")
def health():
    settings = get_settings()
    db_ok = True
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "service": "aetherops-api",
        "version": settings.app_version,
        "database": "ok" if db_ok else "unavailable",
    }

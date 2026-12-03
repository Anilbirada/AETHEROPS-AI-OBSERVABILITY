from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user, hash_password, verify_password
from app.models.auth import User
from app.models.incidents import Incident
from app.models.telemetry import Event
from app.services.queue import INGEST_DLQ_KEY, INGEST_QUEUE_KEY, get_redis_client

router = APIRouter(prefix="/api/v1", tags=["Profile & Admin"])


class ProfileUpdateIn(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    avatar_url: Optional[str] = Field(default=None, max_length=500)
    current_password: Optional[str] = None
    new_password: Optional[str] = Field(default=None, min_length=8, max_length=128)


@router.put("/profile")
def update_profile(
    payload: ProfileUpdateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.avatar_url is not None:
        user.avatar_url = payload.avatar_url.strip()
    if payload.new_password is not None:
        if not payload.current_password or not verify_password(payload.current_password, user.password_hash):
            raise HTTPException(status_code=400, detail="Current password is incorrect")
        user.password_hash = hash_password(payload.new_password)
    db.commit()
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "avatar_url": user.avatar_url,
    }


@router.get("/admin/health")
def platform_health(db: Session = Depends(get_db)):
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    r = get_redis_client()
    redis_ok = r is not None
    queue_depth = r.llen(INGEST_QUEUE_KEY) if r is not None else 0
    dlq_depth = r.llen(INGEST_DLQ_KEY) if r is not None else 0

    total_events = int(db.scalar(select(func.count()).select_from(Event)) or 0)
    open_incidents = int(
        db.scalar(
            select(func.count()).select_from(Incident).where(Incident.status.in_(("open", "acknowledged", "investigating", "reopened")))
        )
        or 0
    )

    return {
        "database": "healthy" if db_ok else "unavailable",
        "redis": "healthy" if redis_ok else "fallback_sync",
        "queue_depth": queue_depth,
        "dlq_depth": dlq_depth,
        "total_events": total_events,
        "open_incidents": open_incidents,
    }

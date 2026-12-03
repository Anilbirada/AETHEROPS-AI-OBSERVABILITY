import asyncio
import json
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    TenantContext,
    decode_access_token,
    get_tenant_context,
    require_min_role,
    resolve_user_workspace_role,
)
from app.models.auth import User
from app.models.incidents import InAppNotification, Incident, NotificationAttempt, NotificationChannel
from app.services.alerting import is_safe_outbound_url
from app.services.detection import notif_dict
from app.services.realtime import broadcaster

router = APIRouter(prefix="/api/v1/notifications", tags=["Notifications"])


class ChannelCreateIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    channel_type: Literal["webhook", "slack", "pagerduty", "email"]
    target: str = Field(..., min_length=3, max_length=500)
    enabled: bool = True


class SnoozeIn(BaseModel):
    minutes: int = Field(default=15, ge=1, le=10080)


@router.get("/channels")
def list_channels(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    q = select(NotificationChannel).order_by(NotificationChannel.created_at.desc())
    if ctx.workspace_id is not None:
        q = q.where(NotificationChannel.workspace_id == ctx.workspace_id)
    rows = db.scalars(q).all()
    return [
        {
            "id": c.id,
            "name": c.name,
            "channel_type": c.channel_type,
            "target": c.target,
            "enabled": c.enabled,
            "created_at": c.created_at.isoformat(),
        }
        for c in rows
    ]


@router.post("/channels", status_code=status.HTTP_201_CREATED)
def create_channel(
    payload: ChannelCreateIn,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    require_min_role(ctx, "workspace_admin")
    if payload.channel_type != "email":
        safe, reason = is_safe_outbound_url(payload.target)
        if not safe:
            raise HTTPException(status_code=400, detail=f"Unsafe notification target URL: {reason}")
    ch = NotificationChannel(
        workspace_id=ctx.workspace_id,
        name=payload.name.strip(),
        channel_type=payload.channel_type,
        target=payload.target.strip(),
        enabled=payload.enabled,
    )
    db.add(ch)
    db.commit()
    db.refresh(ch)
    return {
        "id": ch.id,
        "name": ch.name,
        "channel_type": ch.channel_type,
        "target": ch.target,
        "enabled": ch.enabled,
    }


@router.delete("/channels/{channel_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_channel(
    channel_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    require_min_role(ctx, "workspace_admin")
    ch = db.get(NotificationChannel, channel_id)
    if not ch or (ctx.workspace_id is not None and ch.workspace_id != ctx.workspace_id):
        raise HTTPException(status_code=404, detail="Notification channel not found")
    db.delete(ch)
    db.commit()
    return None


@router.get("/attempts")
def list_attempts(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    q = select(NotificationAttempt).order_by(NotificationAttempt.created_at.desc()).limit(100)
    if ctx.workspace_id is not None:
        q = q.where(NotificationAttempt.workspace_id == ctx.workspace_id)
    rows = db.scalars(q).all()
    return [
        {
            "id": a.id,
            "incident_id": a.incident_id,
            "channel_type": a.channel_type,
            "target": a.target,
            "status": a.status,
            "http_status": a.http_status,
            "error_message": a.error_message,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]


@router.get("/in-app")
def list_in_app_notifications(
    limit: int = Query(50, ge=1, le=200),
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    q = select(InAppNotification).order_by(InAppNotification.created_at.desc()).limit(limit)
    if ctx.workspace_id is not None:
        q = q.where(InAppNotification.workspace_id == ctx.workspace_id)
    rows = db.scalars(q).all()
    unread = sum(1 for r in rows if r.status == "unread")
    return {"unread_count": unread, "items": [notif_dict(r) for r in rows]}


def _get_scoped_notif(db: Session, notif_id: str, ctx: TenantContext) -> InAppNotification:
    n = db.get(InAppNotification, notif_id)
    if not n or (ctx.workspace_id is not None and n.workspace_id != ctx.workspace_id):
        raise HTTPException(status_code=404, detail="Notification not found")
    return n


def _sync_incident_from_notif(db: Session, n: InAppNotification, action: str, actor: str, snooze_minutes: Optional[int] = None) -> None:
    if not n.incident_id:
        return
    inc = db.get(Incident, n.incident_id)
    if not inc:
        return
    now = datetime.now(timezone.utc)
    if action == "acknowledged":
        inc.status = "acknowledged"
        inc.acknowledged_at = now
    elif action == "investigating":
        inc.status = "investigating"
    elif action == "resolved":
        inc.status = "resolved"
        inc.resolved_at = now
    elif action == "reopened":
        inc.status = "reopened"
        inc.resolved_at = None
    elif action == "snoozed" and snooze_minutes:
        inc.snoozed_until = now + timedelta(minutes=snooze_minutes)
    elif action == "muted":
        inc.muted = True

    hist = list(inc.audit_history or [])
    hist.append({"action": action, "actor": actor, "timestamp": now.isoformat(), "detail": f"Updated via notification {n.id}"})
    inc.audit_history = hist


@router.post("/in-app/{notif_id}/read")
def mark_read(notif_id: str, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    n = _get_scoped_notif(db, notif_id, ctx)
    if n.status == "unread":
        n.status = "read"
        db.commit()
    return notif_dict(n)


@router.post("/in-app/{notif_id}/acknowledge")
def ack_notif(notif_id: str, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    require_min_role(ctx, "ai_engineer")
    n = _get_scoped_notif(db, notif_id, ctx)
    n.status = "acknowledged"
    _sync_incident_from_notif(db, n, "acknowledged", ctx.user.email if ctx.user else "operator")
    db.commit()
    return notif_dict(n)


@router.post("/in-app/{notif_id}/investigate")
def investigate_notif(notif_id: str, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    require_min_role(ctx, "ai_engineer")
    n = _get_scoped_notif(db, notif_id, ctx)
    n.status = "investigating"
    _sync_incident_from_notif(db, n, "investigating", ctx.user.email if ctx.user else "operator")
    db.commit()
    return notif_dict(n)


@router.post("/in-app/{notif_id}/snooze")
def snooze_notif(
    notif_id: str,
    payload: SnoozeIn = SnoozeIn(),
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    require_min_role(ctx, "ai_engineer")
    n = _get_scoped_notif(db, notif_id, ctx)
    n.status = "snoozed"
    n.snoozed_until = datetime.now(timezone.utc) + timedelta(minutes=payload.minutes)
    _sync_incident_from_notif(db, n, "snoozed", ctx.user.email if ctx.user else "operator", snooze_minutes=payload.minutes)
    db.commit()
    return notif_dict(n)


@router.post("/in-app/{notif_id}/mute")
def mute_notif(notif_id: str, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    require_min_role(ctx, "ai_engineer")
    n = _get_scoped_notif(db, notif_id, ctx)
    n.status = "muted"
    _sync_incident_from_notif(db, n, "muted", ctx.user.email if ctx.user else "operator")
    db.commit()
    return notif_dict(n)


@router.post("/in-app/{notif_id}/resolve")
def resolve_notif(notif_id: str, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    require_min_role(ctx, "ai_engineer")
    n = _get_scoped_notif(db, notif_id, ctx)
    n.status = "resolved"
    _sync_incident_from_notif(db, n, "resolved", ctx.user.email if ctx.user else "operator")
    db.commit()
    return notif_dict(n)


@router.post("/in-app/{notif_id}/reopen")
def reopen_notif(notif_id: str, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    require_min_role(ctx, "ai_engineer")
    n = _get_scoped_notif(db, notif_id, ctx)
    n.status = "unread"
    _sync_incident_from_notif(db, n, "reopened", ctx.user.email if ctx.user else "operator")
    db.commit()
    return notif_dict(n)


@router.get("/stream")
async def stream_notifications(
    request: Request,
    token: Optional[str] = None,
    workspace_id: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Server-Sent Events stream for real-time alert pop-ups, scoped to verified workspace."""
    settings = get_settings()
    resolved_ws: Optional[str] = None
    if token:
        payload = decode_access_token(token)
        user = db.get(User, payload.get("sub"))
        if not user or not user.is_active:
            raise HTTPException(status_code=401, detail="Invalid user")
        _, resolved_ws, _ = resolve_user_workspace_role(db, user, workspace_id)
    elif settings.auth_required:
        raise HTTPException(status_code=401, detail="Authentication required")

    q = broadcaster.subscribe(resolved_ws)

    async def event_gen():
        try:
            yield f"event: connected\ndata: {json.dumps({'workspace_id': resolved_ws})}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=15.0)
                    yield f"event: alert\ndata: {json.dumps(msg)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            broadcaster.unsubscribe(resolved_ws, q)

    return StreamingResponse(event_gen(), media_type="text/event-stream")

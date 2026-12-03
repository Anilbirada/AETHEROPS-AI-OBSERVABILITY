from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import TenantContext, get_tenant_context, require_min_role
from app.models.incidents import InAppNotification, Incident
from app.services.detection import explain_incident_with_ai

router = APIRouter(prefix="/api/v1/incidents", tags=["Incidents"])


class IncidentActionIn(BaseModel):
    assigned_to: Optional[str] = Field(default=None, max_length=160)
    notes: Optional[str] = Field(default=None, max_length=1000)


class IncidentCommentIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)


def _incident_dict(i: Incident) -> dict:
    return {
        "id": i.id,
        "workspace_id": i.workspace_id,
        "rule_id": i.rule_id,
        "title": i.title,
        "severity": i.severity,
        "status": i.status,
        "metric_name": i.metric_name,
        "metric_value": i.metric_value,
        "threshold": i.threshold,
        "affected_application": i.affected_application,
        "affected_service": i.affected_service,
        "affected_model": i.affected_model,
        "evidence": i.evidence or {},
        "recommended_actions": i.recommended_actions or [],
        "related_trace_id": i.related_trace_id,
        "related_eval_run_id": i.related_eval_run_id,
        "assigned_to": i.assigned_to,
        "notes": i.notes,
        "snoozed_until": i.snoozed_until.isoformat() if i.snoozed_until else None,
        "muted": i.muted,
        "ai_explanation": i.ai_explanation,
        "comments": i.comments or [],
        "audit_history": i.audit_history or [],
        "triggered_at": i.triggered_at.isoformat(),
        "acknowledged_at": i.acknowledged_at.isoformat() if i.acknowledged_at else None,
        "resolved_at": i.resolved_at.isoformat() if i.resolved_at else None,
    }


def _get_scoped_incident(db: Session, incident_id: str, ctx: TenantContext) -> Incident:
    inc = db.get(Incident, incident_id)
    if not inc or (ctx.workspace_id is not None and inc.workspace_id != ctx.workspace_id):
        raise HTTPException(status_code=404, detail="Incident not found")
    return inc


def _append_audit(inc: Incident, action: str, ctx: TenantContext, detail: str = "") -> None:
    hist = list(inc.audit_history or [])
    hist.append(
        {
            "action": action,
            "actor": ctx.user.email if ctx.user else "operator",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "detail": detail,
        }
    )
    inc.audit_history = hist


def _sync_notifications(db: Session, inc: Incident, new_status: str) -> None:
    notifs = db.scalars(select(InAppNotification).where(InAppNotification.incident_id == inc.id)).all()
    for n in notifs:
        n.status = new_status


@router.get("")
def list_incidents(
    status: Optional[str] = None,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    q = select(Incident).order_by(Incident.triggered_at.desc()).limit(100)
    if ctx.workspace_id is not None:
        q = q.where(Incident.workspace_id == ctx.workspace_id)
    if status:
        q = q.where(Incident.status == status)
    return [_incident_dict(i) for i in db.scalars(q).all()]


@router.post("/{incident_id}/acknowledge")
def acknowledge_incident(
    incident_id: str,
    payload: IncidentActionIn = IncidentActionIn(),
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    require_min_role(ctx, "ai_engineer")
    inc = _get_scoped_incident(db, incident_id, ctx)
    inc.status = "acknowledged"
    inc.acknowledged_at = datetime.now(timezone.utc)
    if payload.notes:
        inc.notes = payload.notes
    _append_audit(inc, "acknowledged", ctx, payload.notes or "")
    _sync_notifications(db, inc, "acknowledged")
    db.commit()
    return _incident_dict(inc)


@router.post("/{incident_id}/assign")
def assign_incident(
    incident_id: str,
    payload: IncidentActionIn,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    require_min_role(ctx, "ai_engineer")
    inc = _get_scoped_incident(db, incident_id, ctx)
    inc.assigned_to = payload.assigned_to
    if payload.notes:
        inc.notes = payload.notes
    _append_audit(inc, "assigned", ctx, f"Assigned to {payload.assigned_to}")
    db.commit()
    return _incident_dict(inc)


@router.post("/{incident_id}/investigate")
def investigate_incident(
    incident_id: str,
    payload: IncidentActionIn = IncidentActionIn(),
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    require_min_role(ctx, "ai_engineer")
    inc = _get_scoped_incident(db, incident_id, ctx)
    inc.status = "investigating"
    if payload.notes:
        inc.notes = payload.notes
    _append_audit(inc, "investigating", ctx, payload.notes or "")
    _sync_notifications(db, inc, "investigating")
    db.commit()
    return _incident_dict(inc)


@router.post("/{incident_id}/resolve")
def resolve_incident(
    incident_id: str,
    payload: IncidentActionIn = IncidentActionIn(),
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    require_min_role(ctx, "ai_engineer")
    inc = _get_scoped_incident(db, incident_id, ctx)
    inc.status = "resolved"
    inc.resolved_at = datetime.now(timezone.utc)
    if payload.notes:
        inc.notes = payload.notes
    _append_audit(inc, "resolved", ctx, payload.notes or "")
    _sync_notifications(db, inc, "resolved")
    db.commit()
    return _incident_dict(inc)


@router.post("/{incident_id}/reopen")
def reopen_incident(
    incident_id: str,
    payload: IncidentActionIn = IncidentActionIn(),
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    require_min_role(ctx, "ai_engineer")
    inc = _get_scoped_incident(db, incident_id, ctx)
    inc.status = "reopened"
    inc.resolved_at = None
    if payload.notes:
        inc.notes = payload.notes
    _append_audit(inc, "reopened", ctx, payload.notes or "")
    _sync_notifications(db, inc, "unread")
    db.commit()
    return _incident_dict(inc)


@router.post("/{incident_id}/comments")
def add_incident_comment(
    incident_id: str,
    payload: IncidentCommentIn,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    require_min_role(ctx, "developer")
    inc = _get_scoped_incident(db, incident_id, ctx)
    author = ctx.user.email if ctx.user else "operator"
    comments = list(inc.comments or [])
    comments.append({"author": author, "text": payload.text, "created_at": datetime.now(timezone.utc).isoformat()})
    inc.comments = comments
    _append_audit(inc, "comment_added", ctx, payload.text[:120])
    db.commit()
    return _incident_dict(inc)


@router.post("/{incident_id}/explain")
async def explain_incident(
    incident_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    inc = _get_scoped_incident(db, incident_id, ctx)
    return await explain_incident_with_ai(db, inc)

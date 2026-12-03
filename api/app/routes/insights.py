from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import TenantContext, get_tenant_context
from app.models.insights import AIAnalysisRecord
from app.models.telemetry import Event
from app.services.insights import answer_copilot_query, detect_anomalies, generate_ai_insights

router = APIRouter(prefix="/api/v1/ai", tags=["AI Insights"])


class CopilotAskIn(BaseModel):
    question: str = Field(..., min_length=1, max_length=1000)
    context: str = Field(default="all", max_length=40)


@router.post("/ask")
async def ask_copilot(
    payload: CopilotAskIn,
    ctx: TenantContext = Depends(get_tenant_context),
    s: Session = Depends(get_db),
):
    return await answer_copilot_query(s, payload.question, context_scope=payload.context, workspace_id=ctx.workspace_id)


@router.get("/compliance")
def compliance_summary(ctx: TenantContext = Depends(get_tenant_context), s: Session = Depends(get_db)):
    settings = get_settings()
    q = select(Event).order_by(Event.timestamp.desc()).limit(300)
    if ctx.workspace_id is not None:
        q = q.where(Event.workspace_id == ctx.workspace_id)
    rows = s.scalars(q).all()
    pii_events = [
        {
            "id": e.id,
            "service": e.service,
            "model": e.model,
            "timestamp": e.timestamp.isoformat() if e.timestamp else None,
        }
        for e in rows
        if (e.prompt and "[REDACTED_" in e.prompt) or (e.completion and "[REDACTED_" in e.completion)
    ]
    return {
        "redact_pii_enabled": settings.redact_pii,
        "inspected_events": len(rows),
        "redacted_events_count": len(pii_events),
        "recent_redacted": pii_events[:15],
    }


@router.post("/insights")
async def ai_insights(ctx: TenantContext = Depends(get_tenant_context), s: Session = Depends(get_db)):
    return await generate_ai_insights(s, workspace_id=ctx.workspace_id)


@router.get("/insights/history")
def ai_insights_history(
    limit: int = Query(20, ge=1, le=100),
    ctx: TenantContext = Depends(get_tenant_context),
    s: Session = Depends(get_db),
):
    q = select(AIAnalysisRecord).order_by(AIAnalysisRecord.created_at.desc()).limit(limit)
    if ctx.workspace_id is not None:
        q = q.where(AIAnalysisRecord.workspace_id == ctx.workspace_id)
    rows = s.scalars(q).all()
    return [
        {
            "id": r.id,
            "source": r.source,
            "model": r.model,
            "severity": r.severity,
            "summary": r.summary,
            "affected_services": r.affected_services,
            "affected_models": r.affected_models,
            "anomalies": r.anomalies,
            "insight": r.insight_markdown,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/anomalies")
def get_anomalies(ctx: TenantContext = Depends(get_tenant_context), s: Session = Depends(get_db)):
    return detect_anomalies(s, workspace_id=ctx.workspace_id)

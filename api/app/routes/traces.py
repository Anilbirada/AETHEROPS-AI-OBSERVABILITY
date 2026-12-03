import csv
import io
from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import asc, desc, or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import TenantContext, get_tenant_context
from app.models.auth import Workspace
from app.models.telemetry import Event
from app.services.analytics import OK_STATUSES, parse_time_range

router = APIRouter(prefix="/api/v1/traces", tags=["Trace Explorer"])


def _mask_if_needed(e: Event, capture_prompts: bool) -> dict:
    return {
        "id": e.id,
        "trace_id": e.trace_id or e.id,
        "span_id": e.span_id or e.id,
        "parent_span_id": e.parent_span_id,
        "timestamp": e.timestamp.isoformat() if e.timestamp else None,
        "service": e.service,
        "application": e.application or e.service,
        "environment": e.environment,
        "provider": e.provider or "unknown",
        "kind": e.kind,
        "name": e.name,
        "model": e.model,
        "status": e.status,
        "latency_ms": e.latency_ms,
        "input_tokens": e.input_tokens,
        "output_tokens": e.output_tokens,
        "total_tokens": e.input_tokens + e.output_tokens,
        "cost_usd": e.cost_usd,
        "prompt": e.prompt if capture_prompts else "[MASKED_BY_WORKSPACE_POLICY]",
        "completion": e.completion if capture_prompts else "[MASKED_BY_WORKSPACE_POLICY]",
        "error_message": e.error_message,
        "metadata": e.metadata_json or {},
    }


def _apply_filters(
    q,
    ctx: TenantContext,
    search: Optional[str],
    service: Optional[str],
    environment: Optional[str],
    provider: Optional[str],
    model: Optional[str],
    status_filter: Optional[str],
    time_range: Optional[str],
    start_date: Optional[datetime],
    end_date: Optional[datetime],
):
    if ctx.workspace_id is not None:
        q = q.where(Event.workspace_id == ctx.workspace_id)
    cutoff = parse_time_range(time_range)
    if cutoff is not None:
        q = q.where(Event.timestamp >= cutoff)
    if start_date is not None:
        q = q.where(Event.timestamp >= start_date)
    if end_date is not None:
        q = q.where(Event.timestamp <= end_date)
    if service:
        q = q.where(Event.service == service)
    if environment:
        q = q.where(Event.environment == environment)
    if provider:
        q = q.where(Event.provider == provider)
    if model:
        q = q.where(Event.model == model)
    if status_filter == "error":
        q = q.where(~Event.status.in_(OK_STATUSES))
    elif status_filter == "ok":
        q = q.where(Event.status.in_(OK_STATUSES))
    if search:
        like = f"%{search}%"
        q = q.where(
            or_(
                Event.service.ilike(like),
                Event.model.ilike(like),
                Event.name.ilike(like),
                Event.trace_id.ilike(like),
                Event.id.ilike(like),
            )
        )
    return q


def _capture_prompts_allowed(db: Session, workspace_id: Optional[str]) -> bool:
    if not workspace_id:
        return True
    ws = db.get(Workspace, workspace_id)
    return bool(ws.capture_prompts) if ws else True


@router.get("")
def list_traces(
    q: Optional[str] = None,
    service: Optional[str] = None,
    environment: Optional[str] = None,
    provider: Optional[str] = None,
    model: Optional[str] = None,
    status: Optional[str] = None,
    time_range: Optional[str] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    sort_by: Literal["timestamp", "latency_ms", "cost_usd"] = "timestamp",
    sort_dir: Literal["asc", "desc"] = "desc",
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    col = getattr(Event, sort_by)
    order_expr = asc(col) if sort_dir == "asc" else desc(col)
    stmt = select(Event).order_by(order_expr).offset(offset).limit(limit)
    stmt = _apply_filters(stmt, ctx, q, service, environment, provider, model, status, time_range, start_date, end_date)
    capture = _capture_prompts_allowed(db, ctx.workspace_id)
    return [_mask_if_needed(e, capture) for e in db.scalars(stmt).all()]


@router.get("/compare")
def compare_traces(
    left: str,
    right: str,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    def _summarize(trace_id: str) -> dict:
        stmt = select(Event).where(or_(Event.trace_id == trace_id, Event.id == trace_id)).order_by(Event.timestamp.asc())
        if ctx.workspace_id is not None:
            stmt = stmt.where(Event.workspace_id == ctx.workspace_id)
        spans = db.scalars(stmt).all()
        if not spans:
            raise HTTPException(status_code=404, detail=f"Trace '{trace_id}' not found")
        return {
            "trace_id": trace_id,
            "span_count": len(spans),
            "total_latency_ms": round(sum(s.latency_ms for s in spans), 2),
            "total_tokens": sum(s.input_tokens + s.output_tokens for s in spans),
            "total_cost_usd": round(sum(s.cost_usd for s in spans), 6),
            "errors": sum(1 for s in spans if (s.status or "").lower() not in OK_STATUSES),
            "models": sorted({s.model for s in spans}),
        }

    l_sum = _summarize(left)
    r_sum = _summarize(right)
    return {
        "left": l_sum,
        "right": r_sum,
        "delta": {
            "latency_ms": round(r_sum["total_latency_ms"] - l_sum["total_latency_ms"], 2),
            "tokens": r_sum["total_tokens"] - l_sum["total_tokens"],
            "cost_usd": round(r_sum["total_cost_usd"] - l_sum["total_cost_usd"], 6),
        },
    }


@router.get("/export")
def export_traces(
    format: Literal["csv", "json"] = "csv",
    q: Optional[str] = None,
    service: Optional[str] = None,
    status: Optional[str] = None,
    time_range: Optional[str] = None,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    stmt = select(Event).order_by(Event.timestamp.desc()).limit(1000)
    stmt = _apply_filters(stmt, ctx, q, service, None, None, None, status, time_range, None, None)
    capture = _capture_prompts_allowed(db, ctx.workspace_id)
    rows = [_mask_if_needed(e, capture) for e in db.scalars(stmt).all()]

    if format == "json":
        return {"count": len(rows), "traces": rows}

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "trace_id", "timestamp", "service", "model", "status", "latency_ms", "total_tokens", "cost_usd"])
    for r in rows:
        writer.writerow([r["id"], r["trace_id"], r["timestamp"], r["service"], r["model"], r["status"], r["latency_ms"], r["total_tokens"], r["cost_usd"]])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=aetherops-traces.csv"},
    )


@router.get("/{trace_id}")
def get_trace_timeline(
    trace_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    stmt = select(Event).where(or_(Event.trace_id == trace_id, Event.id == trace_id)).order_by(Event.timestamp.asc())
    if ctx.workspace_id is not None:
        stmt = stmt.where(Event.workspace_id == ctx.workspace_id)
    spans = db.scalars(stmt).all()
    if not spans:
        raise HTTPException(status_code=404, detail="Trace not found")

    capture = _capture_prompts_allowed(db, ctx.workspace_id)
    return {
        "trace_id": trace_id,
        "span_count": len(spans),
        "total_latency_ms": round(sum(s.latency_ms for s in spans), 2),
        "total_tokens": sum(s.input_tokens + s.output_tokens for s in spans),
        "total_cost_usd": round(sum(s.cost_usd for s in spans), 6),
        "spans": [_mask_if_needed(s, capture) for s in spans],
    }

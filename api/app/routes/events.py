import json
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import enforce_ingest_rate_limit
from app.core.security import TenantContext, get_tenant_context, require_min_role
from app.models.telemetry import Event
from app.schemas.telemetry import BatchEventIn, BatchEventOut, EventIn
from app.services.analytics import parse_time_range
from app.services.queue import (
    INGEST_DLQ_KEY,
    INGEST_QUEUE_KEY,
    build_event_model,
    enqueue_telemetry_jobs,
    get_redis_client,
    persist_events_batch,
)

router = APIRouter(prefix="/api/v1/events", tags=["Events"])


def event_dict(e: Event) -> dict:
    return {
        "id": e.id,
        "workspace_id": e.workspace_id,
        "timestamp": e.timestamp.isoformat() if e.timestamp else None,
        "trace_id": e.trace_id,
        "span_id": e.span_id,
        "parent_span_id": e.parent_span_id,
        "service": e.service,
        "application": e.application,
        "environment": e.environment,
        "provider": e.provider,
        "kind": e.kind,
        "name": e.name,
        "model": e.model,
        "status": e.status,
        "latency_ms": e.latency_ms,
        "input_tokens": e.input_tokens,
        "output_tokens": e.output_tokens,
        "total_tokens": e.input_tokens + e.output_tokens,
        "cost_usd": e.cost_usd,
        "prompt": e.prompt,
        "completion": e.completion,
        "error_message": e.error_message,
        "metadata": e.metadata_json or {},
    }


@router.post("", dependencies=[Depends(enforce_ingest_rate_limit)])
def ingest_event(
    payload: EventIn,
    ctx: TenantContext = Depends(get_tenant_context),
    s: Session = Depends(get_db),
):
    require_min_role(ctx, "developer")
    if payload.idempotency_key:
        q = select(Event).where(Event.idempotency_key == payload.idempotency_key)
        if ctx.workspace_id is not None:
            q = q.where(Event.workspace_id == ctx.workspace_id)
        existing = s.scalar(q)
        if existing:
            return {"accepted": True, "id": existing.id, "deduplicated": True}

    e = build_event_model(payload, ctx.workspace_id, db=s)
    s.add(e)
    s.commit()
    s.refresh(e)
    return {"accepted": True, "id": e.id, "deduplicated": False}


@router.post("/batch", response_model=BatchEventOut, dependencies=[Depends(enforce_ingest_rate_limit)])
def ingest_event_batch(
    payload: BatchEventIn,
    ctx: TenantContext = Depends(get_tenant_context),
    s: Session = Depends(get_db),
):
    require_min_role(ctx, "developer")
    accepted, deduplicated, ids = persist_events_batch(
        s, [(item, ctx.workspace_id) for item in payload.events]
    )
    return BatchEventOut(accepted=accepted, deduplicated=deduplicated, ids=ids)


@router.post("/async", status_code=status.HTTP_202_ACCEPTED, dependencies=[Depends(enforce_ingest_rate_limit)])
def ingest_event_async(
    payload: EventIn,
    ctx: TenantContext = Depends(get_tenant_context),
    s: Session = Depends(get_db),
):
    require_min_role(ctx, "developer")
    r = get_redis_client()
    if r is not None:
        job_ids = enqueue_telemetry_jobs(r, [payload], ctx.workspace_id)
        return {"queued": True, "mode": "redis", "job_ids": job_ids}

    e = build_event_model(payload, ctx.workspace_id, db=s)
    s.add(e)
    s.commit()
    return {"queued": False, "mode": "sync_fallback", "id": e.id}


@router.post("/batch/async", status_code=status.HTTP_202_ACCEPTED, dependencies=[Depends(enforce_ingest_rate_limit)])
def ingest_batch_async(
    payload: BatchEventIn,
    ctx: TenantContext = Depends(get_tenant_context),
    s: Session = Depends(get_db),
):
    require_min_role(ctx, "developer")
    r = get_redis_client()
    if r is not None:
        job_ids = enqueue_telemetry_jobs(r, payload.events, ctx.workspace_id)
        return {"queued": True, "mode": "redis", "count": len(job_ids), "job_ids": job_ids}

    accepted, deduplicated, ids = persist_events_batch(
        s, [(item, ctx.workspace_id) for item in payload.events]
    )
    return {"queued": False, "mode": "sync_fallback", "accepted": accepted, "deduplicated": deduplicated, "ids": ids}


@router.get("/queue/stats")
def queue_stats(ctx: TenantContext = Depends(get_tenant_context)):
    require_min_role(ctx, "workspace_admin")
    r = get_redis_client()
    if r is None:
        return {"redis_connected": False, "queue_depth": 0, "dlq_depth": 0}
    return {
        "redis_connected": True,
        "queue_depth": r.llen(INGEST_QUEUE_KEY),
        "dlq_depth": r.llen(INGEST_DLQ_KEY),
    }


@router.get("/queue/dlq")
def list_dlq(limit: int = Query(50, ge=1, le=200), ctx: TenantContext = Depends(get_tenant_context)):
    require_min_role(ctx, "workspace_admin")
    r = get_redis_client()
    if r is None:
        return {"items": []}
    raw_items = r.lrange(INGEST_DLQ_KEY, 0, limit - 1)
    return {"items": [json.loads(x) for x in raw_items]}


@router.post("/queue/dlq/replay")
def replay_dlq(count: int = Query(50, ge=1, le=500), ctx: TenantContext = Depends(get_tenant_context)):
    require_min_role(ctx, "workspace_admin")
    r = get_redis_client()
    if r is None:
        return {"replayed": 0}
    replayed = 0
    for _ in range(count):
        item = r.lpop(INGEST_DLQ_KEY)
        if not item:
            break
        env = json.loads(item)
        env["attempts"] = 0
        r.rpush(INGEST_QUEUE_KEY, json.dumps(env))
        replayed += 1
    return {"replayed": replayed}


@router.get("")
def list_events(
    service: Optional[str] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    model: Optional[str] = None,
    trace_id: Optional[str] = None,
    time_range: Optional[str] = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    ctx: TenantContext = Depends(get_tenant_context),
    s: Session = Depends(get_db),
):
    q = select(Event).order_by(Event.timestamp.desc()).offset(offset).limit(limit)
    if ctx.workspace_id is not None:
        q = q.where(Event.workspace_id == ctx.workspace_id)
    cutoff = parse_time_range(time_range)
    if cutoff is not None:
        q = q.where(Event.timestamp >= cutoff)
    if service:
        q = q.where(Event.service == service)
    if status_filter:
        q = q.where(Event.status == status_filter)
    if model:
        q = q.where(Event.model == model)
    if trace_id:
        q = q.where(Event.trace_id == trace_id)
    return [event_dict(e) for e in s.scalars(q).all()]


@router.get("/{event_id}")
def get_event(
    event_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    s: Session = Depends(get_db),
):
    e = s.get(Event, event_id)
    if not e or (ctx.workspace_id is not None and e.workspace_id != ctx.workspace_id):
        raise HTTPException(status_code=404, detail="Event not found")
    return event_dict(e)

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

import redis
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.redaction import redact_metadata, redact_text
from app.models.telemetry import Event
from app.schemas.telemetry import EventIn
from app.services.pricing import compute_event_cost

logger = logging.getLogger("aetherops.queue")

INGEST_QUEUE_KEY = "aetherops:ingest:queue"
INGEST_DLQ_KEY = "aetherops:ingest:dlq"


def get_redis_client() -> Optional[redis.Redis]:
    settings = get_settings()
    if not settings.redis_url:
        return None
    try:
        client = redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=2)
        client.ping()
        return client
    except Exception as exc:
        logger.warning("Redis unavailable, using synchronous fallback: %s", exc)
        return None


def build_event_model(payload: EventIn, workspace_id: Optional[str], db: Optional[Session] = None) -> Event:
    settings = get_settings()
    prompt = redact_text(payload.prompt) if settings.redact_pii else payload.prompt
    completion = redact_text(payload.completion) if settings.redact_pii else payload.completion
    error_msg = redact_text(payload.error_message) if settings.redact_pii else payload.error_message
    metadata = redact_metadata(payload.metadata) if settings.redact_pii else payload.metadata

    cost_usd = payload.cost_usd
    if cost_usd == 0.0 and db is not None and (payload.input_tokens > 0 or payload.output_tokens > 0):
        cost_usd = compute_event_cost(db, workspace_id, payload.model, payload.input_tokens, payload.output_tokens)

    return Event(
        workspace_id=workspace_id,
        service=payload.service,
        application=payload.application,
        environment=payload.environment,
        provider=payload.provider,
        kind=payload.kind,
        name=payload.name,
        model=payload.model,
        status=payload.status,
        latency_ms=payload.latency_ms,
        input_tokens=payload.input_tokens,
        output_tokens=payload.output_tokens,
        cost_usd=cost_usd,
        prompt=prompt,
        completion=completion,
        error_message=error_msg,
        trace_id=payload.trace_id,
        span_id=payload.span_id,
        parent_span_id=payload.parent_span_id,
        idempotency_key=payload.idempotency_key,
        metadata_json=metadata,
        timestamp=payload.timestamp or datetime.now(timezone.utc),
    )


def persist_events_batch(db: Session, items: list[tuple[EventIn, Optional[str]]]) -> tuple[int, int, list[str]]:
    keys = [item.idempotency_key for item, _ in items if item.idempotency_key]
    existing_map: dict[str, str] = {}
    if keys:
        rows = db.execute(select(Event.idempotency_key, Event.id).where(Event.idempotency_key.in_(keys))).all()
        existing_map = {k: eid for k, eid in rows if k}

    seen_in_batch: set[str] = set()
    to_insert: list[Event] = []
    ids: list[str] = []
    deduplicated = 0

    for item, ws_id in items:
        if item.idempotency_key:
            if item.idempotency_key in existing_map:
                ids.append(existing_map[item.idempotency_key])
                deduplicated += 1
                continue
            if item.idempotency_key in seen_in_batch:
                deduplicated += 1
                continue
            seen_in_batch.add(item.idempotency_key)
        to_insert.append(build_event_model(item, ws_id, db=db))

    if to_insert:
        db.add_all(to_insert)
        db.commit()
        for ev in to_insert:
            ids.append(ev.id)

    return len(to_insert), deduplicated, ids


def enqueue_telemetry_jobs(
    r: Optional[redis.Redis],
    events: list[EventIn],
    workspace_id: Optional[str],
) -> list[str]:
    settings = get_settings()
    if r is None:
        raise RuntimeError("Redis client is required for async queueing")

    depth = r.llen(INGEST_QUEUE_KEY)
    if depth >= settings.queue_max_depth:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Ingestion queue backpressure limit reached",
        )

    job_ids: list[str] = []
    pipe = r.pipeline()
    for ev in events:
        job_id = str(uuid.uuid4())
        job_ids.append(job_id)
        envelope = {
            "job_id": job_id,
            "workspace_id": workspace_id,
            "attempts": 0,
            "enqueued_at": datetime.now(timezone.utc).isoformat(),
            "payload": ev.model_dump(mode="json"),
        }
        pipe.rpush(INGEST_QUEUE_KEY, json.dumps(envelope))
    pipe.execute()
    return job_ids


def process_queue_once(r: Any, db: Session, batch_size: int = 50) -> dict[str, int]:
    """Pop up to batch_size jobs from Redis, persist them, and handle retries/DLQ."""
    settings = get_settings()
    raw_jobs: list[str] = []
    for _ in range(batch_size):
        item = r.lpop(INGEST_QUEUE_KEY)
        if not item:
            break
        raw_jobs.append(item)

    if not raw_jobs:
        return {"processed": 0, "retried": 0, "dlq": 0}

    valid_items: list[tuple[dict, EventIn, Optional[str]]] = []
    retried = 0
    dlq = 0

    for raw in raw_jobs:
        try:
            env = json.loads(raw)
            ev = EventIn.model_validate(env["payload"])
            valid_items.append((env, ev, env.get("workspace_id")))
        except Exception as exc:
            r.rpush(INGEST_DLQ_KEY, json.dumps({"raw": raw, "error": str(exc)}))
            dlq += 1

    if not valid_items:
        return {"processed": 0, "retried": retried, "dlq": dlq}

    try:
        accepted, _, _ = persist_events_batch(db, [(ev, ws) for _, ev, ws in valid_items])
        return {"processed": accepted, "retried": retried, "dlq": dlq}
    except Exception as exc:
        db.rollback()
        for env, _, _ in valid_items:
            env["attempts"] = int(env.get("attempts", 0)) + 1
            env["last_error"] = str(exc)[:300]
            if env["attempts"] <= settings.queue_max_retries:
                r.rpush(INGEST_QUEUE_KEY, json.dumps(env))
                retried += 1
            else:
                r.rpush(INGEST_DLQ_KEY, json.dumps(env))
                dlq += 1
        return {"processed": 0, "retried": retried, "dlq": dlq}

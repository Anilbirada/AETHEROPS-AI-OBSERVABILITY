from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import TenantContext, get_tenant_context
from app.models.telemetry import Event
from app.services.analytics import OK_STATUSES

router = APIRouter(prefix="/api/v1/services", tags=["Service Monitoring"])


@router.get("")
def list_services(
    environment: Optional[str] = None,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    q = select(
        Event.service,
        Event.application,
        Event.environment,
        Event.provider,
        Event.model,
        Event.status,
        Event.latency_ms,
        Event.cost_usd,
        Event.timestamp,
    )
    if ctx.workspace_id is not None:
        q = q.where(Event.workspace_id == ctx.workspace_id)
    if environment:
        q = q.where(Event.environment == environment)

    groups: dict[tuple[str, str], dict] = {}
    for svc, app_name, env, prov, model, st, lat, cost, ts in db.execute(q).all():
        key = (svc, env or "development")
        g = groups.setdefault(
            key,
            {
                "service": svc,
                "application": app_name or svc,
                "environment": env or "development",
                "providers": set(),
                "models": set(),
                "requests": 0,
                "errors": 0,
                "latencies": [],
                "cost_usd": 0.0,
                "last_activity": None,
            },
        )
        if prov:
            g["providers"].add(prov)
        if model:
            g["models"].add(model)
        g["requests"] += 1
        if (st or "").lower() not in OK_STATUSES:
            g["errors"] += 1
        g["latencies"].append(float(lat or 0.0))
        g["cost_usd"] += float(cost or 0.0)
        if ts is not None:
            ts_utc = ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
            if g["last_activity"] is None or ts_utc > g["last_activity"]:
                g["last_activity"] = ts_utc

    now = datetime.now(timezone.utc)
    stale_cutoff = now - timedelta(hours=24)
    out = []
    for g in groups.values():
        lats = sorted(g.pop("latencies"))
        req = g["requests"]
        err_rate = round(g["errors"] / req * 100, 2) if req else 0.0
        avg_lat = round(sum(lats) / len(lats), 1) if lats else 0.0
        p95 = round(lats[min(len(lats) - 1, int(len(lats) * 0.95))], 1) if lats else 0.0
        last_act = g["last_activity"]

        if req == 0 or last_act is None:
            health_status = "unknown"
        elif last_act < stale_cutoff:
            health_status = "stale"
        elif err_rate >= 5.0 or p95 >= 2000.0:
            health_status = "degraded"
        else:
            health_status = "healthy"

        out.append(
            {
                "service": g["service"],
                "application": g["application"],
                "environment": g["environment"],
                "providers": sorted(g["providers"]),
                "models": sorted(g["models"]),
                "requests": req,
                "errors": g["errors"],
                "error_rate": err_rate,
                "avg_latency_ms": avg_lat,
                "p95_latency_ms": p95,
                "cost_usd": round(g["cost_usd"], 5),
                "last_activity": last_act.isoformat() if last_act else None,
                "status": health_status,
            }
        )
    return sorted(out, key=lambda x: x["requests"], reverse=True)

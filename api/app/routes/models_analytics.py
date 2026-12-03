from typing import Optional
from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import TenantContext, get_tenant_context, require_min_role
from app.models.analytics import ModelPricing
from app.models.telemetry import Event
from app.services.analytics import OK_STATUSES, parse_time_range

router = APIRouter(prefix="/api/v1/models", tags=["Model Analytics & Pricing"])


class PricingIn(BaseModel):
    provider: str = Field(default="openai", max_length=60)
    model: str = Field(..., min_length=1, max_length=120)
    input_cost_per_1k: float = Field(..., ge=0)
    output_cost_per_1k: float = Field(..., ge=0)


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, int(len(sorted_vals) * pct))
    return round(sorted_vals[idx], 1)


@router.get("/analytics")
def model_analytics(
    time_range: Optional[str] = None,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    cutoff = parse_time_range(time_range)
    q = select(
        Event.provider,
        Event.model,
        Event.status,
        Event.latency_ms,
        Event.input_tokens,
        Event.output_tokens,
        Event.cost_usd,
    )
    if ctx.workspace_id is not None:
        q = q.where(Event.workspace_id == ctx.workspace_id)
    if cutoff is not None:
        q = q.where(Event.timestamp >= cutoff)

    groups: dict[tuple[str, str], dict] = {}
    for prov, model, st, lat, in_tok, out_tok, cost in db.execute(q).all():
        key = (prov or "unknown", model or "unknown")
        g = groups.setdefault(
            key,
            {
                "provider": key[0],
                "model": key[1],
                "requests": 0,
                "success_count": 0,
                "error_count": 0,
                "latencies": [],
                "input_tokens": 0,
                "output_tokens": 0,
                "cost_usd": 0.0,
            },
        )
        g["requests"] += 1
        if (st or "").lower() in OK_STATUSES:
            g["success_count"] += 1
        else:
            g["error_count"] += 1
        g["latencies"].append(float(lat or 0.0))
        g["input_tokens"] += int(in_tok or 0)
        g["output_tokens"] += int(out_tok or 0)
        g["cost_usd"] += float(cost or 0.0)

    out = []
    for g in groups.values():
        lats = sorted(g.pop("latencies"))
        req = g["requests"]
        out.append(
            {
                **g,
                "total_tokens": g["input_tokens"] + g["output_tokens"],
                "error_rate": round(g["error_count"] / req * 100, 2) if req else 0.0,
                "avg_latency_ms": round(sum(lats) / len(lats), 1) if lats else 0.0,
                "p50_latency_ms": _percentile(lats, 0.50),
                "p95_latency_ms": _percentile(lats, 0.95),
                "p99_latency_ms": _percentile(lats, 0.99),
                "cost_usd": round(g["cost_usd"], 5),
            }
        )
    return sorted(out, key=lambda x: x["requests"], reverse=True)


@router.get("/pricing")
def list_pricing(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    q = select(ModelPricing).order_by(ModelPricing.model.asc(), ModelPricing.version.desc())
    if ctx.workspace_id is not None:
        q = q.where((ModelPricing.workspace_id == ctx.workspace_id) | (ModelPricing.workspace_id.is_(None)))
    rows = db.scalars(q).all()
    return [
        {
            "id": r.id,
            "workspace_id": r.workspace_id,
            "provider": r.provider,
            "model": r.model,
            "input_cost_per_1k": r.input_cost_per_1k,
            "output_cost_per_1k": r.output_cost_per_1k,
            "version": r.version,
            "effective_from": r.effective_from.isoformat(),
        }
        for r in rows
    ]


@router.post("/pricing", status_code=status.HTTP_201_CREATED)
def create_pricing(
    payload: PricingIn,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    require_min_role(ctx, "workspace_admin")
    ver_q = select(func.coalesce(func.max(ModelPricing.version), 0)).where(ModelPricing.model == payload.model)
    if ctx.workspace_id is not None:
        ver_q = ver_q.where(ModelPricing.workspace_id == ctx.workspace_id)
    else:
        ver_q = ver_q.where(ModelPricing.workspace_id.is_(None))
    next_ver = int(db.scalar(ver_q) or 0) + 1

    rec = ModelPricing(
        workspace_id=ctx.workspace_id,
        provider=payload.provider,
        model=payload.model,
        input_cost_per_1k=payload.input_cost_per_1k,
        output_cost_per_1k=payload.output_cost_per_1k,
        version=next_ver,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return {
        "id": rec.id,
        "provider": rec.provider,
        "model": rec.model,
        "input_cost_per_1k": rec.input_cost_per_1k,
        "output_cost_per_1k": rec.output_cost_per_1k,
        "version": rec.version,
    }

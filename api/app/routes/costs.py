from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import TenantContext, get_tenant_context, require_min_role
from app.models.analytics import WorkspaceBudget
from app.models.telemetry import Event
from app.services.analytics import parse_time_range

router = APIRouter(prefix="/api/v1/costs", tags=["Cost & Token Analytics"])


class BudgetIn(BaseModel):
    monthly_limit_usd: float = Field(..., ge=0)
    alert_threshold_pct: float = Field(default=80.0, ge=1, le=100)


@router.get("/summary")
def cost_summary(
    time_range: Optional[str] = "30d",
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    cutoff = parse_time_range(time_range)
    q = select(Event.timestamp, Event.provider, Event.model, Event.service, Event.input_tokens, Event.output_tokens, Event.cost_usd)
    if ctx.workspace_id is not None:
        q = q.where(Event.workspace_id == ctx.workspace_id)
    if cutoff is not None and start_date is None:
        q = q.where(Event.timestamp >= cutoff)
    if start_date is not None:
        q = q.where(Event.timestamp >= start_date)
    if end_date is not None:
        q = q.where(Event.timestamp <= end_date)

    total_cost = 0.0
    total_in = 0
    total_out = 0
    by_provider: dict[str, float] = {}
    by_model: dict[str, float] = {}
    by_service: dict[str, float] = {}
    daily: dict[str, dict] = {}

    for ts, prov, model, svc, in_tok, out_tok, cost in db.execute(q).all():
        c = float(cost or 0.0)
        it = int(in_tok or 0)
        ot = int(out_tok or 0)
        total_cost += c
        total_in += it
        total_out += ot
        p = prov or "unknown"
        m = model or "unknown"
        s = svc or "unknown"
        by_provider[p] = by_provider.get(p, 0.0) + c
        by_model[m] = by_model.get(m, 0.0) + c
        by_service[s] = by_service.get(s, 0.0) + c
        day_key = ts.strftime("%Y-%m-%d") if ts else "unknown"
        d = daily.setdefault(day_key, {"date": day_key, "cost_usd": 0.0, "tokens": 0})
        d["cost_usd"] += c
        d["tokens"] += it + ot

    days_observed = max(1, len(daily))
    projected_monthly = round((total_cost / days_observed) * 30.0, 4)

    sorted_models = sorted(by_model.items(), key=lambda x: x[1], reverse=True)
    recommendations = []
    if sorted_models and total_cost > 0:
        top_model, top_cost = sorted_models[0]
        if top_cost / total_cost > 0.5:
            recommendations.append(
                f"Model '{top_model}' accounts for {round(top_cost / total_cost * 100, 1)}% of spend; evaluate routing simpler prompts to a smaller model."
            )
    if total_in > 0 and total_out / max(1, total_in) > 1.5:
        recommendations.append("Output-to-input token ratio is high; consider max_tokens caps and concise system prompts.")

    return {
        "total_spend_usd": round(total_cost, 5),
        "input_tokens": total_in,
        "output_tokens": total_out,
        "total_tokens": total_in + total_out,
        "projected_monthly_usd": projected_monthly,
        "by_provider": [{"name": k, "cost_usd": round(v, 5)} for k, v in sorted(by_provider.items(), key=lambda x: x[1], reverse=True)],
        "by_model": [{"name": k, "cost_usd": round(v, 5)} for k, v in sorted_models],
        "by_service": [{"name": k, "cost_usd": round(v, 5)} for k, v in sorted(by_service.items(), key=lambda x: x[1], reverse=True)],
        "daily": [{"date": v["date"], "cost_usd": round(v["cost_usd"], 5), "tokens": v["tokens"]} for v in sorted(daily.values(), key=lambda x: x["date"])],
        "recommendations": recommendations,
    }


@router.get("/budget")
def get_budget(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    q = select(WorkspaceBudget)
    if ctx.workspace_id is not None:
        q = q.where(WorkspaceBudget.workspace_id == ctx.workspace_id)
    else:
        q = q.where(WorkspaceBudget.workspace_id.is_(None))
    budget = db.scalar(q)
    limit_usd = budget.monthly_limit_usd if budget else 500.0
    threshold_pct = budget.alert_threshold_pct if budget else 80.0

    cutoff = parse_time_range("30d")
    spend_q = select(func.coalesce(func.sum(Event.cost_usd), 0.0)).where(Event.timestamp >= cutoff)
    if ctx.workspace_id is not None:
        spend_q = spend_q.where(Event.workspace_id == ctx.workspace_id)
    current_spend = float(db.scalar(spend_q) or 0.0)
    pct_used = round((current_spend / limit_usd) * 100, 2) if limit_usd > 0 else 0.0

    return {
        "monthly_limit_usd": limit_usd,
        "alert_threshold_pct": threshold_pct,
        "current_spend_usd": round(current_spend, 5),
        "percent_used": pct_used,
        "alert_triggered": pct_used >= threshold_pct,
    }


@router.put("/budget")
def update_budget(
    payload: BudgetIn,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    require_min_role(ctx, "workspace_admin")
    q = select(WorkspaceBudget)
    if ctx.workspace_id is not None:
        q = q.where(WorkspaceBudget.workspace_id == ctx.workspace_id)
    else:
        q = q.where(WorkspaceBudget.workspace_id.is_(None))
    budget = db.scalar(q)
    if not budget:
        budget = WorkspaceBudget(
            workspace_id=ctx.workspace_id,
            monthly_limit_usd=payload.monthly_limit_usd,
            alert_threshold_pct=payload.alert_threshold_pct,
        )
        db.add(budget)
    else:
        budget.monthly_limit_usd = payload.monthly_limit_usd
        budget.alert_threshold_pct = payload.alert_threshold_pct
        budget.updated_at = datetime.now(timezone.utc)
    db.commit()
    return get_budget(ctx=ctx, db=db)

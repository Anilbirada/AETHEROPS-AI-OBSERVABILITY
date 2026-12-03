from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import TenantContext, get_tenant_context, require_min_role
from app.models.telemetry import AlertRule
from app.schemas.telemetry import AlertRuleCreate, AlertRuleUpdate
from app.services.alerting import evaluate_alert_rules
from app.services.analytics import get_overview_metrics
from app.services.detection import _create_alert_and_incident, run_intelligent_detection

router = APIRouter(prefix="/api/v1/alerts", tags=["Alerts"])


class TestAlertIn(BaseModel):
    severity: Literal["critical", "high", "medium", "low"] = "critical"
    title: str = Field(default="Test Alert: Model P95 latency threshold exceeded", max_length=240)
    service: str = Field(default="support-copilot", max_length=120)
    model: str = Field(default="gpt-4o-mini", max_length=120)


def _evaluate_condition(value: float, condition: str, threshold: float) -> bool:
    if condition == "gt":
        return value > threshold
    if condition == "gte":
        return value >= threshold
    if condition == "lt":
        return value < threshold
    if condition == "lte":
        return value <= threshold
    return value > threshold


def _rule_to_dict(r: AlertRule, ov: dict) -> dict:
    value = float(ov.get(r.metric, 0.0) or 0.0)
    triggered = bool(r.enabled) and _evaluate_condition(value, r.condition, r.threshold)
    return {
        "id": r.id,
        "workspace_id": r.workspace_id,
        "name": r.name,
        "description": r.description,
        "application": r.application,
        "model": r.model,
        "metric": r.metric,
        "condition": r.condition,
        "threshold": r.threshold,
        "window_minutes": r.window_minutes,
        "severity": r.severity,
        "cooldown_minutes": r.cooldown_minutes,
        "notification_channels": r.notification_channels or [],
        "value": value,
        "enabled": r.enabled,
        "status": "firing" if triggered else "normal",
    }


@router.post("/evaluate")
def evaluate_alerts_now(ctx: TenantContext = Depends(get_tenant_context), s: Session = Depends(get_db)):
    require_min_role(ctx, "ai_engineer")
    return evaluate_alert_rules(s, workspace_id=ctx.workspace_id)


@router.post("/detect")
def detect_anomalies_now(ctx: TenantContext = Depends(get_tenant_context), s: Session = Depends(get_db)):
    require_min_role(ctx, "ai_engineer")
    return run_intelligent_detection(s, workspace_id=ctx.workspace_id)


@router.post("/test", status_code=status.HTTP_201_CREATED)
def trigger_test_alert(
    payload: TestAlertIn = TestAlertIn(),
    ctx: TenantContext = Depends(get_tenant_context),
    s: Session = Depends(get_db),
):
    """Explicitly labelled test-alert trigger for demonstrations; never fakes live telemetry."""
    require_min_role(ctx, "developer")
    notif = _create_alert_and_incident(
        s,
        workspace_id=ctx.workspace_id,
        dedup_key=f"test:{payload.severity}:{payload.service}",
        title=f"[TEST ALERT] {payload.title}",
        severity=payload.severity,
        metric_name="p95_latency_ms",
        observed_value=3420.0,
        threshold=2000.0,
        affected_application=payload.service,
        affected_service=payload.service,
        affected_model=payload.model,
        evidence={"test_trigger": True, "note": "Manually triggered demonstration alert"},
        recommended_actions=["Acknowledge or resolve this test alert", "Verify real-time pop-up and notification channels"],
        is_test=True,
    )
    return {"triggered": True, "notification": notif}


@router.get("")
def list_alerts(ctx: TenantContext = Depends(get_tenant_context), s: Session = Depends(get_db)):
    q = select(AlertRule).order_by(AlertRule.id.asc())
    if ctx.workspace_id is not None:
        q = q.where(AlertRule.workspace_id == ctx.workspace_id)
    rules = s.scalars(q).all()
    if not rules:
        rules = [
            AlertRule(name="Error rate above 5%", metric="error_rate", condition="gt", threshold=5, severity="critical", enabled=True),
            AlertRule(name="P95 latency above 2s", metric="p95_latency_ms", condition="gt", threshold=2000, severity="high", enabled=True),
            AlertRule(name="Daily spend above $25", metric="spend_usd", condition="gt", threshold=25, severity="medium", enabled=True),
        ]
    ov = get_overview_metrics(s, workspace_id=ctx.workspace_id)
    return [_rule_to_dict(r, ov) for r in rules]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_alert_rule(
    payload: AlertRuleCreate,
    ctx: TenantContext = Depends(get_tenant_context),
    s: Session = Depends(get_db),
):
    require_min_role(ctx, "ai_engineer")
    rule = AlertRule(
        workspace_id=ctx.workspace_id,
        name=payload.name,
        description=payload.description,
        application=payload.application,
        model=payload.model,
        metric=payload.metric,
        condition=payload.condition,
        threshold=payload.threshold,
        window_minutes=payload.window_minutes,
        severity=payload.severity,
        cooldown_minutes=payload.cooldown_minutes,
        notification_channels=payload.notification_channels,
        enabled=payload.enabled,
    )
    s.add(rule)
    s.commit()
    s.refresh(rule)
    ov = get_overview_metrics(s, workspace_id=ctx.workspace_id)
    return _rule_to_dict(rule, ov)


@router.patch("/{rule_id}")
def update_alert_rule(
    rule_id: int,
    payload: AlertRuleUpdate,
    ctx: TenantContext = Depends(get_tenant_context),
    s: Session = Depends(get_db),
):
    require_min_role(ctx, "ai_engineer")
    rule = s.get(AlertRule, rule_id)
    if not rule or (ctx.workspace_id is not None and rule.workspace_id != ctx.workspace_id):
        raise HTTPException(status_code=404, detail="Alert rule not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(rule, field, value)
    s.commit()
    s.refresh(rule)
    ov = get_overview_metrics(s, workspace_id=ctx.workspace_id)
    return _rule_to_dict(rule, ov)


@router.delete("/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_alert_rule(
    rule_id: int,
    ctx: TenantContext = Depends(get_tenant_context),
    s: Session = Depends(get_db),
):
    require_min_role(ctx, "ai_engineer")
    rule = s.get(AlertRule, rule_id)
    if not rule or (ctx.workspace_id is not None and rule.workspace_id != ctx.workspace_id):
        raise HTTPException(status_code=404, detail="Alert rule not found")
    s.delete(rule)
    s.commit()
    return None

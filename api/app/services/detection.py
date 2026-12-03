import re
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.analytics import WorkspaceBudget
from app.models.incidents import InAppNotification, Incident, NotificationChannel
from app.models.telemetry import AlertRule, EvalRun, Event
from app.services.alerting import _evaluate_condition, dispatch_notification
from app.services.analytics import OK_STATUSES, get_overview_metrics
from app.services.realtime import broadcaster

_INJECTION_RE = re.compile(
    r"(?i)(ignore\s+(all\s+)?previous\s+instructions|reveal\s+(your\s+)?system\s+prompt|bypass\s+safety|jailbreak)"
)
_SENSITIVE_MARKER_RE = re.compile(r"\[REDACTED_(API_KEY|AWS_KEY|TOKEN|SSN|CARD)\]")


def notif_dict(n: InAppNotification) -> dict:
    return {
        "id": n.id,
        "workspace_id": n.workspace_id,
        "incident_id": n.incident_id,
        "rule_id": n.rule_id,
        "title": n.title,
        "severity": n.severity,
        "status": n.status,
        "affected_application": n.affected_application,
        "affected_service": n.affected_service,
        "affected_model": n.affected_model,
        "metric_name": n.metric_name,
        "observed_value": n.observed_value,
        "threshold": n.threshold,
        "evidence": n.evidence or {},
        "recommended_actions": n.recommended_actions or [],
        "related_trace_id": n.related_trace_id,
        "related_eval_run_id": n.related_eval_run_id,
        "snoozed_until": n.snoozed_until.isoformat() if n.snoozed_until else None,
        "is_test": n.is_test,
        "created_at": n.created_at.isoformat(),
    }


def _severity_normalize(sev: str) -> str:
    s = (sev or "medium").lower()
    if s == "warning":
        return "high"
    if s == "info":
        return "low"
    return s if s in ("critical", "high", "medium", "low") else "medium"


def _create_alert_and_incident(
    db: Session,
    *,
    workspace_id: Optional[str],
    dedup_key: str,
    title: str,
    severity: str,
    metric_name: str,
    observed_value: float,
    threshold: float,
    affected_application: Optional[str] = None,
    affected_service: Optional[str] = None,
    affected_model: Optional[str] = None,
    evidence: Optional[dict] = None,
    recommended_actions: Optional[list[str]] = None,
    related_trace_id: Optional[str] = None,
    related_eval_run_id: Optional[int] = None,
    rule_id: Optional[int] = None,
    channel_ids: Optional[list[str]] = None,
    is_test: bool = False,
) -> Optional[dict]:
    now = datetime.now(timezone.utc)
    sev = _severity_normalize(severity)

    # Duplicate suppression: check active, muted, or non-expired snoozed incident with same dedup_key
    existing_q = select(Incident).where(
        Incident.dedup_key == dedup_key,
        Incident.status.in_(("open", "acknowledged", "investigating", "reopened")),
    )
    if workspace_id is not None:
        existing_q = existing_q.where(Incident.workspace_id == workspace_id)
    else:
        existing_q = existing_q.where(Incident.workspace_id.is_(None))

    existing = db.scalar(existing_q)
    if existing and not is_test:
        if existing.muted:
            return None
        if existing.snoozed_until is not None:
            sn = existing.snoozed_until if existing.snoozed_until.tzinfo else existing.snoozed_until.replace(tzinfo=timezone.utc)
            if sn > now:
                return None
        return None

    inc = Incident(
        workspace_id=workspace_id,
        rule_id=rule_id,
        dedup_key=dedup_key,
        title=title,
        severity=sev,
        status="open",
        metric_name=metric_name,
        metric_value=observed_value,
        threshold=threshold,
        affected_application=affected_application,
        affected_service=affected_service,
        affected_model=affected_model,
        evidence=evidence or {},
        recommended_actions=recommended_actions or [],
        related_trace_id=related_trace_id,
        related_eval_run_id=related_eval_run_id,
        audit_history=[{"action": "detected", "actor": "aetherops-detector", "timestamp": now.isoformat(), "detail": title}],
        triggered_at=now,
    )
    db.add(inc)
    db.flush()

    notif = InAppNotification(
        workspace_id=workspace_id,
        incident_id=inc.id,
        rule_id=rule_id,
        title=title,
        severity=sev,
        status="unread",
        affected_application=affected_application,
        affected_service=affected_service,
        affected_model=affected_model,
        metric_name=metric_name,
        observed_value=observed_value,
        threshold=threshold,
        evidence=evidence or {},
        recommended_actions=recommended_actions or [],
        related_trace_id=related_trace_id,
        related_eval_run_id=related_eval_run_id,
        is_test=is_test,
        created_at=now,
    )
    db.add(notif)
    db.flush()

    # Dispatch configured notification channels
    ch_q = select(NotificationChannel).where(NotificationChannel.enabled.is_(True))
    if workspace_id is not None:
        ch_q = ch_q.where(NotificationChannel.workspace_id == workspace_id)
    if channel_ids:
        ch_q = ch_q.where(NotificationChannel.id.in_(channel_ids))
    for ch in db.scalars(ch_q).all():
        dispatch_notification(db, ch, inc)

    db.commit()
    db.refresh(notif)
    payload = notif_dict(notif)
    broadcaster.publish(workspace_id, payload)
    return payload


def run_intelligent_detection(db: Session, workspace_id: Optional[str] = None) -> dict:
    """Run deterministic & statistical anomaly detection across telemetry, evals, budgets, and rules."""
    created: list[dict] = []

    # 1. Inspect recent events (last 200 in workspace)
    ev_q = select(Event).order_by(Event.timestamp.desc()).limit(200)
    if workspace_id is not None:
        ev_q = ev_q.where(Event.workspace_id == workspace_id)
    events = db.scalars(ev_q).all()

    if events:
        # 1a. Prompt injection detection
        inj_hits = [e for e in events if e.prompt and _INJECTION_RE.search(e.prompt)]
        if inj_hits:
            e = inj_hits[0]
            res = _create_alert_and_incident(
                db,
                workspace_id=workspace_id,
                dedup_key=f"prompt_injection:{e.service}",
                title=f"Prompt injection attempt detected on {e.service}",
                severity="critical",
                metric_name="prompt_injection_count",
                observed_value=float(len(inj_hits)),
                threshold=0.0,
                affected_application=e.application or e.service,
                affected_service=e.service,
                affected_model=e.model,
                evidence={"sample_event_id": e.id, "matched_count": len(inj_hits)},
                recommended_actions=["Block offending session/user", "Review input guardrails and system prompt isolation"],
                related_trace_id=e.trace_id or e.id,
            )
            if res:
                created.append(res)

        # 1b. Sensitive info exposure in completions
        sec_hits = [e for e in events if e.completion and _SENSITIVE_MARKER_RE.search(e.completion)]
        if sec_hits:
            e = sec_hits[0]
            res = _create_alert_and_incident(
                db,
                workspace_id=workspace_id,
                dedup_key=f"sensitive_exposure:{e.service}",
                title=f"Sensitive credential/PII pattern in model output ({e.service})",
                severity="critical",
                metric_name="sensitive_output_count",
                observed_value=float(len(sec_hits)),
                threshold=0.0,
                affected_application=e.application or e.service,
                affected_service=e.service,
                affected_model=e.model,
                evidence={"sample_event_id": e.id, "count": len(sec_hits)},
                recommended_actions=["Rotate exposed credentials immediately", "Enable strict output DLP filtering"],
                related_trace_id=e.trace_id or e.id,
            )
            if res:
                created.append(res)

        # 1c. RAG retrieval failures & Agent tool errors
        rag_errs = [e for e in events if e.kind == "retrieval" and (e.status or "").lower() not in OK_STATUSES]
        if rag_errs:
            e = rag_errs[0]
            res = _create_alert_and_incident(
                db,
                workspace_id=workspace_id,
                dedup_key=f"rag_failure:{e.service}",
                title=f"RAG retrieval failure on {e.service}",
                severity="high",
                metric_name="rag_failure_count",
                observed_value=float(len(rag_errs)),
                threshold=0.0,
                affected_application=e.application or e.service,
                affected_service=e.service,
                affected_model=e.model,
                evidence={"error_message": e.error_message, "count": len(rag_errs)},
                recommended_actions=["Verify vector database connectivity and index health", "Check embedding model latency"],
                related_trace_id=e.trace_id or e.id,
            )
            if res:
                created.append(res)

        tool_errs = [e for e in events if e.kind == "tool" and (e.status or "").lower() not in OK_STATUSES]
        if tool_errs:
            e = tool_errs[0]
            res = _create_alert_and_incident(
                db,
                workspace_id=workspace_id,
                dedup_key=f"tool_error:{e.service}",
                title=f"Agent tool execution error on {e.service}",
                severity="high",
                metric_name="tool_error_count",
                observed_value=float(len(tool_errs)),
                threshold=0.0,
                affected_application=e.application or e.service,
                affected_service=e.service,
                affected_model=e.model,
                evidence={"tool_name": e.name, "error_message": e.error_message, "count": len(tool_errs)},
                recommended_actions=["Inspect downstream tool API schema and timeouts", "Add fallback tool handling"],
                related_trace_id=e.trace_id or e.id,
            )
            if res:
                created.append(res)

        # 1d. Statistical token consumption anomaly (> 2.5x average and > 1500 tokens)
        toks = [e.input_tokens + e.output_tokens for e in events]
        avg_tok = sum(toks) / len(toks)
        spike_events = [e for e in events if avg_tok > 0 and (e.input_tokens + e.output_tokens) > max(1500, avg_tok * 2.5)]
        if spike_events:
            e = spike_events[0]
            val = float(e.input_tokens + e.output_tokens)
            res = _create_alert_and_incident(
                db,
                workspace_id=workspace_id,
                dedup_key=f"token_spike:{e.service}:{e.model}",
                title=f"Token consumption anomaly on {e.service} ({e.model})",
                severity="medium",
                metric_name="total_tokens",
                observed_value=val,
                threshold=round(max(1500.0, avg_tok * 2.5), 1),
                affected_application=e.application or e.service,
                affected_service=e.service,
                affected_model=e.model,
                evidence={"avg_tokens": round(avg_tok, 1), "spike_tokens": val},
                recommended_actions=["Check prompt context stuffing or unbounded chat history", "Set max_tokens limits"],
                related_trace_id=e.trace_id or e.id,
            )
            if res:
                created.append(res)

    # 2. Evaluation score degradation & hallucination check
    eval_q = select(EvalRun).order_by(EvalRun.created_at.desc()).limit(10)
    if workspace_id is not None:
        eval_q = eval_q.where(EvalRun.workspace_id == workspace_id)
    for ev in db.scalars(eval_q).all():
        if ev.quality < 75.0 or ev.groundedness < 70.0 or ev.safety < 90.0:
            res = _create_alert_and_incident(
                db,
                workspace_id=workspace_id,
                dedup_key=f"eval_degradation:{ev.suite}:{ev.model}",
                title=f"Evaluation degradation on '{ev.suite}' ({ev.model})",
                severity="critical" if ev.safety < 90.0 else "high",
                metric_name="evaluation_score",
                observed_value=min(ev.quality, ev.groundedness, ev.safety),
                threshold=75.0,
                affected_model=ev.model,
                evidence={"quality": ev.quality, "groundedness": ev.groundedness, "safety": ev.safety},
                recommended_actions=["Block model/prompt promotion", "Inspect failing evaluation test cases"],
                related_eval_run_id=ev.id,
            )
            if res:
                created.append(res)

    # 3. Cost budget threshold violation
    b_q = select(WorkspaceBudget)
    if workspace_id is not None:
        b_q = b_q.where(WorkspaceBudget.workspace_id == workspace_id)
    else:
        b_q = b_q.where(WorkspaceBudget.workspace_id.is_(None))
    budget = db.scalar(b_q)
    if budget and budget.monthly_limit_usd > 0:
        ov30 = get_overview_metrics(db, time_range="30d", workspace_id=workspace_id)
        pct = round((ov30["spend_usd"] / budget.monthly_limit_usd) * 100, 1)
        if pct >= budget.alert_threshold_pct:
            res = _create_alert_and_incident(
                db,
                workspace_id=workspace_id,
                dedup_key=f"budget_violation:{workspace_id or 'global'}",
                title=f"Cost budget threshold exceeded ({pct}% of ${budget.monthly_limit_usd})",
                severity="critical" if pct >= 100.0 else "high",
                metric_name="budget_percent_used",
                observed_value=pct,
                threshold=budget.alert_threshold_pct,
                evidence={"current_spend_usd": ov30["spend_usd"], "monthly_limit_usd": budget.monthly_limit_usd},
                recommended_actions=["Route non-critical traffic to lower-cost models", "Enforce per-tenant token quotas"],
            )
            if res:
                created.append(res)

    # 4. Configured AlertRule evaluation
    r_q = select(AlertRule).where(AlertRule.enabled.is_(True))
    if workspace_id is not None:
        r_q = r_q.where(AlertRule.workspace_id == workspace_id)
    ov_ws = get_overview_metrics(db, workspace_id=workspace_id)
    for rule in db.scalars(r_q).all():
        val = float(ov_ws.get(rule.metric, 0.0) or 0.0)
        if not _evaluate_condition(val, rule.condition, rule.threshold):
            continue
        res = _create_alert_and_incident(
            db,
            workspace_id=rule.workspace_id,
            dedup_key=f"rule:{rule.id}",
            title=f"{rule.name} ({rule.metric}={val})",
            severity=rule.severity,
            metric_name=rule.metric,
            observed_value=val,
            threshold=rule.threshold,
            affected_application=rule.application,
            affected_model=rule.model,
            evidence={"rule_name": rule.name, "condition": rule.condition, "window_minutes": rule.window_minutes},
            recommended_actions=["Inspect recent traces for affected service/model", "Acknowledge or assign incident"],
            rule_id=rule.id,
            channel_ids=rule.notification_channels or [],
        )
        if res:
            rule.last_triggered_at = datetime.now(timezone.utc)
            db.commit()
            created.append(res)

    return {"detected": len(created), "alerts": created}


async def explain_incident_with_ai(db: Session, incident: Incident) -> dict:
    """Generate structured AI explanation separating confirmed telemetry evidence from hypotheses."""
    settings = get_settings()
    confirmed_facts = {
        "incident_id": incident.id,
        "title": incident.title,
        "severity": incident.severity,
        "metric": incident.metric_name,
        "observed_value": incident.metric_value,
        "threshold": incident.threshold,
        "affected_service": incident.affected_service,
        "affected_model": incident.affected_model,
        "evidence": incident.evidence or {},
    }

    explanation = {
        "source": "local-diagnostics",
        "what_happened": f"{incident.title}. Observed {incident.metric_name}={incident.metric_value} (threshold: {incident.threshold}).",
        "why_it_may_have_happened": [
            "Hypothesis: Upstream model provider latency/rate-limit or prompt/context size change.",
            "Hypothesis: Recent deployment or retrieval index degradation.",
        ],
        "actual_evidence": confirmed_facts,
        "potential_impact": f"{incident.severity.upper()} severity impact on {incident.affected_service or 'monitored AI services'}.",
        "recommended_troubleshooting_steps": incident.recommended_actions
        or [
            "Inspect the related trace timeline and error_message fields.",
            "Compare P95 latency and error rates across models.",
            "Check recent prompt or evaluation regressions.",
        ],
        "suggested_regression_tests": [
            f"Add an evaluation test case covering {incident.metric_name} edge cases on {incident.affected_model or 'target model'}.",
            "Run safety & groundedness regression suite before next deployment.",
        ],
    }

    if settings.ai_base_url and settings.ai_api_key:
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.post(
                    f"{settings.ai_base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {settings.ai_api_key}"},
                    json={
                        "model": settings.ai_model,
                        "messages": [
                            {
                                "role": "system",
                                "content": "You are an AI SRE. Explain this alert concisely, separating confirmed facts from hypotheses.",
                            },
                            {"role": "user", "content": f"Explain incident: {confirmed_facts}"},
                        ],
                    },
                )
                r.raise_for_status()
                explanation["source"] = "configured-model"
                explanation["ai_narrative"] = r.json()["choices"][0]["message"]["content"]
        except Exception as exc:
            explanation["ai_warning"] = str(exc)[:180]

    incident.ai_explanation = explanation
    history = list(incident.audit_history or [])
    history.append(
        {
            "action": "ai_explained",
            "actor": "aetherops-ai",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "detail": f"Generated explanation via {explanation['source']}",
        }
    )
    incident.audit_history = history
    db.commit()
    return explanation

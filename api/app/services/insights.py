from collections import Counter
from typing import Optional
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.insights import AIAnalysisRecord
from app.models.telemetry import EvalRun, Event
from app.services.analytics import OK_STATUSES, get_overview_metrics


def detect_anomalies(session: Session, workspace_id: Optional[str] = None) -> dict:
    """Detect operational anomalies from actual telemetry and evaluation records."""
    ov_all = get_overview_metrics(session, time_range="24h", workspace_id=workspace_id)
    ov_recent = get_overview_metrics(session, time_range="1h", workspace_id=workspace_id)

    q = select(Event).order_by(Event.timestamp.desc()).limit(200)
    if workspace_id is not None:
        q = q.where(Event.workspace_id == workspace_id)
    rows = session.scalars(q).all()

    failures = [e for e in rows if (e.status or "").lower() not in OK_STATUSES]
    slow = sorted(rows, key=lambda e: e.latency_ms, reverse=True)[:5]

    anomalies: list[dict] = []
    if ov_all["requests"] > 0 and ov_all["error_rate"] >= 5.0:
        anomalies.append(
            {
                "type": "error_rate_elevated",
                "severity": "critical" if ov_all["error_rate"] >= 15.0 else "high",
                "metric": "error_rate",
                "value": ov_all["error_rate"],
                "detail": f"24h error rate is {ov_all['error_rate']}% ({ov_all['errors']} failed requests).",
            }
        )
    if ov_recent["requests"] > 0 and ov_all["error_rate"] > 0 and ov_recent["error_rate"] > ov_all["error_rate"] * 1.5:
        anomalies.append(
            {
                "type": "error_spike_1h",
                "severity": "high",
                "metric": "error_rate_1h",
                "value": ov_recent["error_rate"],
                "detail": f"Last-hour error rate ({ov_recent['error_rate']}%) exceeds 24h baseline ({ov_all['error_rate']}%).",
            }
        )
    if ov_all["p95_latency_ms"] >= 2000.0:
        anomalies.append(
            {
                "type": "latency_degradation",
                "severity": "high" if ov_all["p95_latency_ms"] >= 4000 else "medium",
                "metric": "p95_latency_ms",
                "value": ov_all["p95_latency_ms"],
                "detail": f"P95 latency is {ov_all['p95_latency_ms']} ms.",
            }
        )

    # Repeated error messages
    err_msgs = Counter(e.error_message for e in failures if e.error_message)
    for msg, cnt in err_msgs.most_common(2):
        if cnt >= 2:
            anomalies.append(
                {
                    "type": "repeated_error",
                    "severity": "medium",
                    "metric": "error_count",
                    "value": cnt,
                    "detail": f"Repeated error ({cnt}x): {msg[:120]}",
                }
            )

    # Check evaluation regressions
    ev_q = select(EvalRun).order_by(EvalRun.created_at.desc()).limit(10)
    if workspace_id is not None:
        ev_q = ev_q.where(EvalRun.workspace_id == workspace_id)
    for ev in session.scalars(ev_q).all():
        if ev.quality < 80.0 or ev.safety < 90.0:
            anomalies.append(
                {
                    "type": "evaluation_regression",
                    "severity": "high",
                    "metric": "evaluation_score",
                    "value": min(ev.quality, ev.safety),
                    "detail": f"Eval suite '{ev.suite}' ({ev.model}) scored quality={ev.quality}, safety={ev.safety}.",
                }
            )

    affected_services = sorted({e.service for e in failures} | {e.service for e in slow if e.latency_ms >= 2000})
    affected_models = sorted({e.model for e in failures} | {e.model for e in slow if e.latency_ms >= 2000})

    severity = "low"
    if any(a["severity"] == "critical" for a in anomalies):
        severity = "critical"
    elif any(a["severity"] == "high" for a in anomalies):
        severity = "high"
    elif anomalies:
        severity = "medium"

    return {
        "severity": severity,
        "anomalies": anomalies,
        "affected_services": affected_services,
        "affected_models": affected_models,
        "evidence": {
            "overview_24h": ov_all,
            "overview_1h": ov_recent,
            "recent_failures": [
                {"id": e.id, "service": e.service, "model": e.model, "latency_ms": e.latency_ms, "error": e.error_message}
                for e in failures[:5]
            ],
            "slowest_calls": [
                {"id": e.id, "service": e.service, "model": e.model, "latency_ms": e.latency_ms}
                for e in slow[:3]
            ],
        },
    }


def local_insight(ov: dict, diag: dict) -> tuple[str, str, list[str]]:
    if not ov["requests"]:
        msg = "No telemetry is available yet. Load demo data or send events to begin monitoring."
        return msg, msg, []

    summary = (
        f"Observed {ov['requests']} requests ({ov['error_rate']}% error rate, "
        f"{ov['p95_latency_ms']} ms p95 latency, ${ov['spend_usd']:.4f} spend)."
    )
    recommendations = [
        "Break latency down across retrieval, model inference, and tool execution spans.",
        "Add bounded retries with exponential backoff and circuit breakers for upstream provider timeouts.",
        "Configure per-model token caps and workspace budget thresholds to prevent spend spikes.",
        "Run regression evaluation suites before promoting prompt or model changes.",
    ]
    lines = [
        "### Executive diagnosis",
        f"- **Severity:** `{diag['severity']}`",
        f"- **Observed Telemetry Evidence:** {summary}",
        "### Detected anomalies",
    ]
    if diag["anomalies"]:
        for a in diag["anomalies"]:
            lines.append(f"- **[{a['severity'].upper()}]** {a['detail']}")
    else:
        lines.append("- No active anomalies detected in the inspected window.")

    lines.append("### Possible root causes (hypotheses)")
    if diag["affected_models"]:
        lines.append(
            f"- Elevated errors or latency may be linked to `{', '.join(diag['affected_models'])}` on `{', '.join(diag['affected_services'] or ['all services'])}` (verify provider status and request payload sizes)."
        )
    else:
        lines.append("- No clear failure cluster identified; continue monitoring.")

    lines.append("### Recommended actions")
    for idx, rec in enumerate(recommendations, 1):
        lines.append(f"{idx}. {rec}")

    return summary, "\n".join(lines), recommendations


async def _call_configured_provider(prompt: str) -> tuple[str, str]:
    settings = get_settings()
    base = settings.ai_base_url
    key = settings.ai_api_key
    model = settings.ai_model

    async with httpx.AsyncClient(timeout=20) as client:
        if "anthropic.com" in base:
            r = await client.post(
                f"{base}/messages",
                headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                json={
                    "model": model,
                    "max_tokens": 800,
                    "system": "You are a senior AI SRE. Separate confirmed telemetry evidence from speculative root-cause hypotheses.",
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
            r.raise_for_status()
            return model, r.json()["content"][0]["text"]

        r = await client.post(
            f"{base}/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={
                "model": model,
                "messages": [
                    {
                        "role": "system",
                        "content": "You are a senior AI SRE. Separate confirmed telemetry evidence from speculative root-cause hypotheses, and format as concise markdown.",
                    },
                    {"role": "user", "content": prompt},
                ],
            },
        )
        r.raise_for_status()
        return model, r.json()["choices"][0]["message"]["content"]


async def generate_ai_insights(session: Session, workspace_id: Optional[str] = None) -> dict:
    settings = get_settings()
    diag = detect_anomalies(session, workspace_id=workspace_id)
    ov = diag["evidence"]["overview_24h"]
    summary, local_md, recommendations = local_insight(ov, diag)

    source = "local-diagnostics"
    model_used: Optional[str] = None
    insight_md = local_md
    warning: Optional[str] = None

    if settings.ai_base_url and settings.ai_api_key:
        prompt = (
            f"Analyze this AI observability snapshot. Separate confirmed telemetry evidence from hypotheses.\n"
            f"Severity: {diag['severity']}\nAnomalies: {diag['anomalies']}\nEvidence: {diag['evidence']}"
        )
        try:
            model_used, insight_md = await _call_configured_provider(prompt)
            source = "configured-model"
        except Exception as ex:
            source = "local-fallback"
            warning = str(ex)[:180]

    record = AIAnalysisRecord(
        workspace_id=workspace_id,
        source=source,
        model=model_used,
        severity=diag["severity"],
        summary=summary,
        affected_services=diag["affected_services"],
        affected_models=diag["affected_models"],
        anomalies=diag["anomalies"],
        evidence=diag["evidence"],
        recommendations=recommendations,
        insight_markdown=insight_md,
    )
    session.add(record)
    session.commit()
    session.refresh(record)

    out = {
        "id": record.id,
        "source": source,
        "model": model_used,
        "severity": record.severity,
        "summary": record.summary,
        "affected_services": record.affected_services,
        "affected_models": record.affected_models,
        "anomalies": record.anomalies,
        "evidence": record.evidence,
        "recommendations": record.recommendations,
        "insight": record.insight_markdown,
        "created_at": record.created_at.isoformat(),
    }
    if warning:
        out["warning"] = warning
    return out


async def answer_copilot_query(
    session: Session,
    question: str,
    context_scope: str = "all",
    workspace_id: Optional[str] = None,
) -> dict:
    """Answer natural-language observability questions grounded in real workspace telemetry."""
    settings = get_settings()
    diag = detect_anomalies(session, workspace_id=workspace_id)
    ov = diag["evidence"]["overview_24h"]

    q = select(Event).order_by(Event.timestamp.desc()).limit(200)
    if workspace_id is not None:
        q = q.where(Event.workspace_id == workspace_id)
    if context_scope in ("production", "staging", "development"):
        q = q.where(Event.environment == context_scope)
    rows = session.scalars(q).all()

    failures = [e for e in rows if (e.status or "").lower() not in OK_STATUSES]
    pii_hits = [
        e for e in rows
        if (e.prompt and "[REDACTED_" in e.prompt) or (e.completion and "[REDACTED_" in e.completion)
    ]
    by_svc: dict[str, dict] = {}
    for e in rows:
        s = by_svc.setdefault(e.service, {"requests": 0, "errors": 0, "cost": 0.0, "tokens": 0})
        s["requests"] += 1
        if (e.status or "").lower() not in OK_STATUSES:
            s["errors"] += 1
        s["cost"] += float(e.cost_usd or 0.0)
        s["tokens"] += int(e.input_tokens + e.output_tokens)

    ql = question.lower()
    if "pii" in ql or "compliance" in ql or "sensitive" in ql or "redac" in ql:
        answer = (
            f"**Compliance & PII Summary ({context_scope}):** Observed **{len(pii_hits)}** events with redacted PII/secrets "
            f"out of **{len(rows)}** recent events. Automatic PII redaction is **{'enabled' if settings.redact_pii else 'disabled'}**."
        )
    elif "cost" in ql or "spend" in ql or "token" in ql or "budget" in ql:
        top_svc = sorted(by_svc.items(), key=lambda x: x[1]["cost"], reverse=True)[:3]
        svc_str = ", ".join(f"{k} (${v['cost']:.4f})" for k, v in top_svc) or "none"
        answer = (
            f"**Cost & Token Summary ({context_scope}):** 24h spend is **${ov['spend_usd']:.4f}** across **{ov['tokens']:,} tokens**. "
            f"Top services by cost: {svc_str}."
        )
    elif "fail" in ql or "error" in ql or "troubleshoot" in ql or "incident" in ql or "alert" in ql:
        err_svcs = sorted({e.service for e in failures})
        answer = (
            f"**Reliability & Failure Summary ({context_scope}):** **{len(failures)}** failed requests out of **{len(rows)}** inspected "
            f"(24h error rate **{ov['error_rate']}%**, P95 latency **{ov['p95_latency_ms']} ms**). "
            f"Affected agents/services: **{', '.join(err_svcs) if err_svcs else 'none'}**."
        )
    else:
        answer = (
            f"**Telemetry Snapshot ({context_scope}):** **{ov['requests']}** requests across **{ov['services']}** agents/services "
            f"and **{ov['models']}** models. Error rate is **{ov['error_rate']}%**, P95 latency is **{ov['p95_latency_ms']} ms**, "
            f"and 24h spend is **${ov['spend_usd']:.4f}**."
        )

    source = "local-copilot"
    if settings.ai_base_url and settings.ai_api_key:
        try:
            prompt = (
                f"Question: {question}\nContext scope: {context_scope}\n"
                f"Confirmed telemetry: {ov}\nServices: {by_svc}\nPII redacted count: {len(pii_hits)}"
            )
            _, answer = await _call_configured_provider(prompt)
            source = "configured-model"
        except Exception:
            pass

    return {
        "question": question,
        "context": context_scope,
        "source": source,
        "answer": answer,
        "metrics": ov,
        "pii_redacted_events": len(pii_hits),
        "services": by_svc,
    }

from datetime import datetime, timedelta, timezone
from typing import Optional
from sqlalchemy import case, func, select, text
from sqlalchemy.orm import Session
from app.models.telemetry import Event

OK_STATUSES = ("ok", "success", "200")


def parse_time_range(time_range: Optional[str]) -> Optional[datetime]:
    """Convert shorthand range ('1h', '24h', '7d', '30d') into a UTC cutoff timestamp."""
    if not time_range or time_range == "all":
        return None
    mapping = {
        "1h": timedelta(hours=1),
        "24h": timedelta(hours=24),
        "7d": timedelta(days=7),
        "30d": timedelta(days=30),
    }
    delta = mapping.get(time_range.lower())
    if not delta:
        return None
    return datetime.now(timezone.utc) - delta


def _error_expr():
    return case((func.lower(Event.status).in_(OK_STATUSES), 0), else_=1)


def _compute_p95_latency(
    session: Session,
    cutoff: Optional[datetime],
    service: Optional[str] = None,
    workspace_id: Optional[str] = None,
) -> float:
    dialect = session.bind.dialect.name if session.bind is not None else "sqlite"
    if dialect == "postgresql":
        clauses = []
        params = {}
        if cutoff is not None:
            clauses.append("timestamp >= :cutoff")
            params["cutoff"] = cutoff
        if service is not None:
            clauses.append("service = :service")
            params["service"] = service
        if workspace_id is not None:
            clauses.append("workspace_id = :workspace_id")
            params["workspace_id"] = workspace_id
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = text(
            f"SELECT COALESCE(percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms), 0) FROM events {where_sql}"
        )
        val = session.execute(sql, params).scalar()
        return round(float(val or 0.0), 1)

    q = select(Event.latency_ms).order_by(Event.latency_ms.asc())
    if cutoff is not None:
        q = q.where(Event.timestamp >= cutoff)
    if service is not None:
        q = q.where(Event.service == service)
    if workspace_id is not None:
        q = q.where(Event.workspace_id == workspace_id)
    latencies = session.scalars(q).all()
    if not latencies:
        return 0.0
    idx = min(len(latencies) - 1, int(len(latencies) * 0.95))
    return round(float(latencies[idx]), 1)


def _pct_delta(current: float, previous: float) -> Optional[float]:
    if previous == 0:
        return None
    return round(((current - previous) / previous) * 100, 1)


def get_overview_metrics(
    session: Session,
    time_range: Optional[str] = None,
    service: Optional[str] = None,
    workspace_id: Optional[str] = None,
) -> dict:
    cutoff = parse_time_range(time_range)
    err_expr = _error_expr()

    q = select(
        func.count(Event.id).label("requests"),
        func.coalesce(func.sum(err_expr), 0).label("errors"),
        func.coalesce(func.sum(Event.input_tokens + Event.output_tokens), 0).label("tokens"),
        func.coalesce(func.sum(Event.cost_usd), 0.0).label("spend_usd"),
        func.count(func.distinct(Event.service)).label("services"),
        func.count(func.distinct(Event.model)).label("models"),
    )
    if cutoff is not None:
        q = q.where(Event.timestamp >= cutoff)
    if service is not None:
        q = q.where(Event.service == service)
    if workspace_id is not None:
        q = q.where(Event.workspace_id == workspace_id)

    row = session.execute(q).one()
    total = int(row.requests or 0)
    errors = int(row.errors or 0)
    err_rate = round(errors / total * 100, 2) if total else 0.0
    p95 = _compute_p95_latency(session, cutoff, service, workspace_id)
    tokens = int(row.tokens or 0)
    spend = round(float(row.spend_usd or 0.0), 5)

    deltas = {"requests_pct": None, "error_rate_diff": None, "p95_latency_pct": None, "tokens_pct": None, "spend_pct": None}
    if cutoff is not None:
        window = datetime.now(timezone.utc) - cutoff
        prev_start = cutoff - window
        pq = select(
            func.count(Event.id).label("requests"),
            func.coalesce(func.sum(err_expr), 0).label("errors"),
            func.coalesce(func.sum(Event.input_tokens + Event.output_tokens), 0).label("tokens"),
            func.coalesce(func.sum(Event.cost_usd), 0.0).label("spend_usd"),
        ).where(Event.timestamp >= prev_start, Event.timestamp < cutoff)
        if service is not None:
            pq = pq.where(Event.service == service)
        if workspace_id is not None:
            pq = pq.where(Event.workspace_id == workspace_id)
        prow = session.execute(pq).one()
        ptotal = int(prow.requests or 0)
        perrors = int(prow.errors or 0)
        perr_rate = round(perrors / ptotal * 100, 2) if ptotal else 0.0
        deltas = {
            "requests_pct": _pct_delta(total, ptotal),
            "error_rate_diff": round(err_rate - perr_rate, 2) if ptotal else None,
            "p95_latency_pct": None,
            "tokens_pct": _pct_delta(tokens, int(prow.tokens or 0)),
            "spend_pct": _pct_delta(spend, float(prow.spend_usd or 0.0)),
        }

    return {
        "requests": total,
        "error_rate": err_rate,
        "p95_latency_ms": p95,
        "tokens": tokens,
        "spend_usd": spend,
        "services": int(row.services or 0),
        "models": int(row.models or 0),
        "errors": errors,
        "deltas": deltas,
    }


def get_breakdown_metrics(
    session: Session,
    time_range: Optional[str] = None,
    workspace_id: Optional[str] = None,
) -> dict:
    cutoff = parse_time_range(time_range)
    err_expr = _error_expr()

    def _group(column):
        q = select(
            func.coalesce(column, "unknown").label("name"),
            func.count(Event.id).label("requests"),
            func.coalesce(func.sum(err_expr), 0).label("errors"),
            func.coalesce(func.sum(Event.input_tokens + Event.output_tokens), 0).label("tokens"),
            func.coalesce(func.sum(Event.cost_usd), 0.0).label("cost"),
            func.coalesce(func.avg(Event.latency_ms), 0.0).label("avg_latency"),
        ).group_by(column)
        if cutoff is not None:
            q = q.where(Event.timestamp >= cutoff)
        if workspace_id is not None:
            q = q.where(Event.workspace_id == workspace_id)

        results = []
        for r in session.execute(q).all():
            req = int(r.requests or 0)
            errs = int(r.errors or 0)
            results.append(
                {
                    "name": r.name or "unknown",
                    "requests": req,
                    "errors": errs,
                    "tokens": int(r.tokens or 0),
                    "cost": round(float(r.cost or 0.0), 5),
                    "latency": round(float(r.avg_latency or 0.0) * req, 1),
                    "error_rate": round(errs / req * 100, 1) if req else 0.0,
                    "avg_latency_ms": round(float(r.avg_latency or 0.0), 1),
                }
            )
        return sorted(results, key=lambda x: x["requests"], reverse=True)

    return {
        "services": _group(Event.service),
        "models": _group(Event.model),
    }

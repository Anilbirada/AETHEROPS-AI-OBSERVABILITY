import ipaddress
import socket
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlparse

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.incidents import Incident, NotificationAttempt, NotificationChannel
from app.models.telemetry import AlertRule
from app.services.analytics import get_overview_metrics


def is_safe_outbound_url(url: str) -> tuple[bool, str]:
    """Validate outbound webhook/Slack/PagerDuty URLs against SSRF."""
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return False, "Malformed URL"

    if parsed.scheme not in ("https", "http"):
        return False, "URL scheme must be https or http"
    host = (parsed.hostname or "").lower()
    if not host:
        return False, "Missing hostname"
    if host in ("localhost", "127.0.0.1", "::1", "0.0.0.0") or host.endswith(".local"):
        return False, "Loopback and local hostnames are blocked"

    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False, f"Private or reserved IP blocked: {ip}"
    except ValueError:
        # Hostname: resolve DNS if available; if resolution returns private IP, block it
        try:
            infos = socket.getaddrinfo(host, None)
            for info in infos:
                addr = info[4][0]
                ip = ipaddress.ip_address(addr)
                if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                    return False, f"Resolved private IP blocked: {ip}"
        except socket.gaierror:
            pass

    return True, "ok"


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


def dispatch_notification(
    db: Session,
    channel: NotificationChannel,
    incident: Incident,
) -> NotificationAttempt:
    payload = {
        "incident_id": incident.id,
        "title": incident.title,
        "severity": incident.severity,
        "status": incident.status,
        "metric": incident.metric_name,
        "value": incident.metric_value,
        "threshold": incident.threshold,
        "triggered_at": incident.triggered_at.isoformat(),
    }

    if channel.channel_type == "email":
        attempt = NotificationAttempt(
            workspace_id=incident.workspace_id,
            incident_id=incident.id,
            channel_id=channel.id,
            channel_type="email",
            target=channel.target,
            status="delivered",
            http_status=None,
            payload=payload,
        )
        db.add(attempt)
        return attempt

    safe, reason = is_safe_outbound_url(channel.target)
    if not safe:
        attempt = NotificationAttempt(
            workspace_id=incident.workspace_id,
            incident_id=incident.id,
            channel_id=channel.id,
            channel_type=channel.channel_type,
            target=channel.target,
            status="blocked_ssrf",
            error_message=reason,
            payload=payload,
        )
        db.add(attempt)
        return attempt

    body = payload
    if channel.channel_type == "slack":
        body = {"text": f"[{incident.severity.upper()}] {incident.title} ({incident.metric_name}={incident.metric_value})"}

    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.post(channel.target, json=body)
        attempt = NotificationAttempt(
            workspace_id=incident.workspace_id,
            incident_id=incident.id,
            channel_id=channel.id,
            channel_type=channel.channel_type,
            target=channel.target,
            status="delivered" if resp.status_code < 400 else "failed",
            http_status=resp.status_code,
            error_message=None if resp.status_code < 400 else resp.text[:300],
            payload=body,
        )
    except Exception as exc:
        attempt = NotificationAttempt(
            workspace_id=incident.workspace_id,
            incident_id=incident.id,
            channel_id=channel.id,
            channel_type=channel.channel_type,
            target=channel.target,
            status="failed",
            error_message=str(exc)[:300],
            payload=body,
        )
    db.add(attempt)
    return attempt


def evaluate_alert_rules(db: Session, workspace_id: Optional[str] = None) -> dict:
    q = select(AlertRule).where(AlertRule.enabled.is_(True))
    if workspace_id is not None:
        q = q.where(AlertRule.workspace_id == workspace_id)
    rules = db.scalars(q).all()

    now = datetime.now(timezone.utc)
    created_incidents: list[str] = []
    deduplicated = 0
    notifications_sent = 0

    ov_cache: dict[Optional[str], dict] = {}
    for rule in rules:
        ws_id = rule.workspace_id
        if ws_id not in ov_cache:
            ov_cache[ws_id] = get_overview_metrics(db, workspace_id=ws_id)
        ov = ov_cache[ws_id]
        val = float(ov.get(rule.metric, 0.0) or 0.0)
        if not _evaluate_condition(val, rule.condition, rule.threshold):
            continue

        # Check cooldown
        if rule.last_triggered_at is not None:
            last_ts = rule.last_triggered_at if rule.last_triggered_at.tzinfo else rule.last_triggered_at.replace(tzinfo=timezone.utc)
            if now - last_ts < timedelta(minutes=rule.cooldown_minutes):
                deduplicated += 1
                continue

        # Check if an active incident already exists for this rule
        active = db.scalar(
            select(Incident).where(
                Incident.rule_id == rule.id,
                Incident.status.in_(("open", "acknowledged", "investigating", "reopened")),
            )
        )
        if active:
            deduplicated += 1
            continue

        inc = Incident(
            workspace_id=ws_id,
            rule_id=rule.id,
            title=f"{rule.name} ({rule.metric}={val})",
            severity=rule.severity,
            status="open",
            metric_name=rule.metric,
            metric_value=val,
            threshold=rule.threshold,
            triggered_at=now,
        )
        db.add(inc)
        db.flush()
        rule.last_triggered_at = now
        created_incidents.append(inc.id)

        # Dispatch notifications to configured channels (or all enabled workspace channels if none specified)
        ch_q = select(NotificationChannel).where(NotificationChannel.enabled.is_(True))
        if ws_id is not None:
            ch_q = ch_q.where(NotificationChannel.workspace_id == ws_id)
        if rule.notification_channels:
            ch_q = ch_q.where(NotificationChannel.id.in_(rule.notification_channels))
        for ch in db.scalars(ch_q).all():
            dispatch_notification(db, ch, inc)
            notifications_sent += 1

    db.commit()
    return {
        "evaluated": len(rules),
        "incidents_created": len(created_incidents),
        "deduplicated": deduplicated,
        "notifications_dispatched": notifications_sent,
        "incident_ids": created_incidents,
    }

import re
from typing import Any

_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # API keys & bearer tokens
    (re.compile(r"\b(sk-(?:proj-|ant-)?[A-Za-z0-9_\-]{16,})\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\b(AIza[0-9A-Za-z_\-]{20,})\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\b(AKIA[0-9A-Z]{16})\b"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9\-._~+/]+=*"), "Bearer [REDACTED_TOKEN]"),
    # Email addresses
    (re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    # US SSNs
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[REDACTED_SSN]"),
    # Credit card-like 13-19 digit sequences
    (re.compile(r"\b(?:\d[ -]*?){13,19}\b"), "[REDACTED_CARD]"),
    # Phone numbers (e.g. +1-555-123-4567 or (555) 123-4567)
    (re.compile(r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]?\d{3}[\s.-]?\d{4}(?!\w)"), "[REDACTED_PHONE]"),
]


def redact_text(value: str | None) -> str | None:
    """Redact common PII and credential patterns from text payloads."""
    if not value:
        return value
    result = value
    for pattern, replacement in _PATTERNS:
        result = pattern.sub(replacement, result)
    return result


def redact_metadata(data: dict[str, Any] | None) -> dict[str, Any]:
    """Recursively redact sensitive string values and secret-like keys in metadata."""
    if not data:
        return {}
    sensitive_keys = {"api_key", "apikey", "token", "secret", "password", "authorization", "auth"}
    cleaned: dict[str, Any] = {}
    for k, v in data.items():
        if str(k).lower() in sensitive_keys:
            cleaned[k] = "[REDACTED]"
        elif isinstance(v, str):
            cleaned[k] = redact_text(v)
        elif isinstance(v, dict):
            cleaned[k] = redact_metadata(v)
        else:
            cleaned[k] = v
    return cleaned

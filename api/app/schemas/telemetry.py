from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class EventIn(BaseModel):
    service: str = Field(default="demo-service", min_length=1, max_length=120)
    application: Optional[str] = Field(default=None, max_length=120)
    environment: str = Field(default="development", max_length=40)
    provider: Optional[str] = Field(default=None, max_length=60)
    kind: str = Field(default="llm", max_length=40)
    name: str = Field(default="model_call", min_length=1, max_length=160)
    model: str = Field(default="unknown", max_length=120)
    status: str = Field(default="ok", max_length=24)
    latency_ms: float = Field(default=0.0, ge=0)
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0.0, ge=0)
    prompt: Optional[str] = None
    completion: Optional[str] = None
    error_message: Optional[str] = None
    trace_id: Optional[str] = Field(default=None, max_length=64)
    span_id: Optional[str] = Field(default=None, max_length=64)
    parent_span_id: Optional[str] = Field(default=None, max_length=64)
    idempotency_key: Optional[str] = Field(default=None, max_length=128)
    metadata: dict[str, Any] = Field(default_factory=dict)
    timestamp: Optional[datetime] = None


class EventOut(BaseModel):
    id: str
    timestamp: Optional[str]
    trace_id: Optional[str] = None
    span_id: Optional[str] = None
    parent_span_id: Optional[str] = None
    service: str
    application: Optional[str] = None
    environment: str
    provider: Optional[str] = None
    kind: str
    name: str
    model: str
    status: str
    latency_ms: float
    input_tokens: int
    output_tokens: int
    total_tokens: int
    cost_usd: float
    prompt: Optional[str] = None
    completion: Optional[str] = None
    error_message: Optional[str] = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class BatchEventIn(BaseModel):
    events: list[EventIn] = Field(..., min_length=1, max_length=500)


class BatchEventOut(BaseModel):
    accepted: int
    deduplicated: int
    ids: list[str]


class AlertRuleCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=400)
    application: Optional[str] = Field(default=None, max_length=120)
    model: Optional[str] = Field(default=None, max_length=120)
    metric: Literal["error_rate", "p95_latency_ms", "p99_latency_ms", "spend_usd", "requests", "tokens", "errors"]
    condition: Literal["gt", "gte", "lt", "lte"] = "gt"
    threshold: float
    window_minutes: int = Field(default=60, ge=1, le=10080)
    severity: Literal["info", "warning", "critical", "high", "medium", "low"] = "warning"
    cooldown_minutes: int = Field(default=15, ge=0, le=10080)
    notification_channels: list[str] = Field(default_factory=list)
    enabled: bool = True


class AlertRuleUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=400)
    application: Optional[str] = Field(default=None, max_length=120)
    model: Optional[str] = Field(default=None, max_length=120)
    metric: Optional[Literal["error_rate", "p95_latency_ms", "p99_latency_ms", "spend_usd", "requests", "tokens", "errors"]] = None
    condition: Optional[Literal["gt", "gte", "lt", "lte"]] = None
    threshold: Optional[float] = None
    window_minutes: Optional[int] = Field(default=None, ge=1, le=10080)
    severity: Optional[Literal["info", "warning", "critical", "high", "medium", "low"]] = None
    cooldown_minutes: Optional[int] = Field(default=None, ge=0, le=10080)
    notification_channels: Optional[list[str]] = None
    enabled: Optional[bool] = None


class AlertRuleOut(BaseModel):
    id: Optional[int]
    name: str
    description: Optional[str] = None
    metric: str
    condition: str
    threshold: float
    window_minutes: int
    severity: str
    value: float
    enabled: bool
    status: Literal["firing", "normal"]

"""Lightweight AetherOps Python SDK for LLM, RAG, and Agent telemetry."""
from __future__ import annotations

import time
import uuid
from contextlib import contextmanager
from typing import Any, Optional

import httpx


class AetherOpsClient:
    def __init__(
        self,
        api_key: str,
        endpoint: str = "http://localhost:8090",
        service: str = "ai-app",
        environment: str = "production",
        use_gateway: bool = True,
        timeout: float = 5.0,
    ) -> None:
        self.api_key = api_key
        self.endpoint = endpoint.rstrip("/")
        self.service = service
        self.environment = environment
        self.use_gateway = use_gateway
        self.timeout = timeout
        self._buffer: list[dict[str, Any]] = []

    def _headers(self) -> dict[str, str]:
        return {"Content-Type": "application/json", "X-API-Key": self.api_key}

    def track(
        self,
        name: str,
        model: str = "unknown",
        provider: Optional[str] = None,
        kind: str = "llm",
        status: str = "ok",
        latency_ms: float = 0.0,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cost_usd: float = 0.0,
        prompt: Optional[str] = None,
        completion: Optional[str] = None,
        error_message: Optional[str] = None,
        trace_id: Optional[str] = None,
        span_id: Optional[str] = None,
        parent_span_id: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
        buffer: bool = False,
    ) -> dict[str, Any]:
        payload = {
            "service": self.service,
            "environment": self.environment,
            "provider": provider,
            "kind": kind,
            "name": name,
            "model": model,
            "status": status,
            "latency_ms": round(latency_ms, 2),
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost_usd": cost_usd,
            "prompt": prompt,
            "completion": completion,
            "error_message": error_message,
            "trace_id": trace_id or str(uuid.uuid4())[:16],
            "span_id": span_id or str(uuid.uuid4())[:16],
            "parent_span_id": parent_span_id,
            "idempotency_key": str(uuid.uuid4()),
            "metadata": metadata or {},
        }
        if buffer:
            self._buffer.append(payload)
            return {"buffered": True, "count": len(self._buffer)}

        path = "/v1/telemetry" if self.use_gateway else "/api/v1/events"
        with httpx.Client(timeout=self.timeout) as client:
            res = client.post(f"{self.endpoint}{path}", json=payload, headers=self._headers())
            res.raise_for_status()
            return res.json()

    def flush(self) -> dict[str, Any]:
        if not self._buffer:
            return {"accepted": 0}
        batch = list(self._buffer)
        self._buffer.clear()
        path = "/v1/telemetry/batch" if self.use_gateway else "/api/v1/events/batch"
        with httpx.Client(timeout=self.timeout) as client:
            res = client.post(f"{self.endpoint}{path}", json={"events": batch}, headers=self._headers())
            res.raise_for_status()
            return res.json()

    @contextmanager
    def span(
        self,
        name: str,
        model: str = "unknown",
        provider: Optional[str] = None,
        kind: str = "llm",
        trace_id: Optional[str] = None,
        parent_span_id: Optional[str] = None,
        prompt: Optional[str] = None,
    ):
        t_id = trace_id or str(uuid.uuid4())[:16]
        s_id = str(uuid.uuid4())[:16]
        start = time.perf_counter()
        ctx: dict[str, Any] = {
            "trace_id": t_id,
            "span_id": s_id,
            "status": "ok",
            "input_tokens": 0,
            "output_tokens": 0,
            "cost_usd": 0.0,
            "completion": None,
            "error_message": None,
            "metadata": {},
        }
        try:
            yield ctx
        except Exception as exc:
            ctx["status"] = "error"
            ctx["error_message"] = str(exc)
            raise
        finally:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            self.track(
                name=name,
                model=model,
                provider=provider,
                kind=kind,
                status=ctx["status"],
                latency_ms=elapsed_ms,
                input_tokens=ctx["input_tokens"],
                output_tokens=ctx["output_tokens"],
                cost_usd=ctx["cost_usd"],
                prompt=prompt,
                completion=ctx["completion"],
                error_message=ctx["error_message"],
                trace_id=t_id,
                span_id=s_id,
                parent_span_id=parent_span_id,
                metadata=ctx["metadata"],
            )

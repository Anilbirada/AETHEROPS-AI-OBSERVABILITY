import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.core.database import Base, get_db
from app.main import app


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_obs.db"
    test_engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()
    test_engine.dispose()


def test_health(client: TestClient):
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["service"] == "aetherops-api"


def test_single_and_batch_ingest_with_idempotency_and_redaction(client: TestClient):
    # Single event with PII and secret in prompt/metadata
    payload = {
        "service": "checkout-ai",
        "environment": "production",
        "provider": "openai",
        "kind": "llm",
        "name": "answer_customer",
        "model": "gpt-4o-mini",
        "status": "ok",
        "latency_ms": 420.5,
        "input_tokens": 100,
        "output_tokens": 50,
        "cost_usd": 0.0012,
        "idempotency_key": "idem-1001",
        "prompt": "Contact user@example.com with key sk-proj-abcdefghijklmnopqrstuvwxyz1234",
        "completion": "Call +1-555-234-5678 for support.",
        "metadata": {"api_key": "supersecret", "region": "us-east-1"},
    }
    r1 = client.post("/api/v1/events", json=payload)
    assert r1.status_code == 200
    assert r1.json()["accepted"] is True
    assert r1.json()["deduplicated"] is False
    event_id = r1.json()["id"]

    # Duplicate idempotency_key should deduplicate
    r2 = client.post("/api/v1/events", json=payload)
    assert r2.status_code == 200
    assert r2.json()["deduplicated"] is True
    assert r2.json()["id"] == event_id

    # Verify PII & secrets were redacted
    detail = client.get(f"/api/v1/events/{event_id}")
    assert detail.status_code == 200
    data = detail.json()
    assert "user@example.com" not in data["prompt"]
    assert "[REDACTED_EMAIL]" in data["prompt"]
    assert "sk-proj-" not in data["prompt"]
    assert "[REDACTED_API_KEY]" in data["prompt"]
    assert "[REDACTED_PHONE]" in data["completion"]
    assert data["metadata"]["api_key"] == "[REDACTED]"

    # Batch ingestion with one duplicate and two new events
    batch_res = client.post(
        "/api/v1/events/batch",
        json={
            "events": [
                payload,
                {
                    "service": "checkout-ai",
                    "name": "retrieve",
                    "model": "gpt-4.1",
                    "status": "error",
                    "latency_ms": 2500.0,
                    "input_tokens": 200,
                    "output_tokens": 0,
                    "cost_usd": 0.002,
                    "idempotency_key": "idem-1002",
                },
                {
                    "service": "rag-bot",
                    "name": "generate",
                    "model": "claude-3.5-sonnet",
                    "status": "ok",
                    "latency_ms": 800.0,
                    "input_tokens": 300,
                    "output_tokens": 100,
                    "cost_usd": 0.005,
                    "idempotency_key": "idem-1002",  # duplicate inside same batch
                },
            ]
        },
    )
    assert batch_res.status_code == 200
    bdata = batch_res.json()
    assert bdata["accepted"] == 1
    assert bdata["deduplicated"] == 2


def test_sql_aggregations_and_time_range(client: TestClient):
    client.post(
        "/api/v1/events/batch",
        json={
            "events": [
                {"service": "svc-a", "model": "gpt-4o-mini", "status": "ok", "latency_ms": 100, "input_tokens": 50, "output_tokens": 50, "cost_usd": 0.01},
                {"service": "svc-a", "model": "gpt-4o-mini", "status": "error", "latency_ms": 3000, "input_tokens": 100, "output_tokens": 0, "cost_usd": 0.02},
                {"service": "svc-b", "model": "claude-3.5-sonnet", "status": "ok", "latency_ms": 500, "input_tokens": 200, "output_tokens": 100, "cost_usd": 0.03},
            ]
        },
    )
    ov = client.get("/api/v1/overview?time_range=24h").json()
    assert ov["requests"] == 3
    assert ov["errors"] == 1
    assert ov["error_rate"] == 33.33
    assert ov["tokens"] == 500
    assert ov["services"] == 2
    assert ov["models"] == 2

    bd = client.get("/api/v1/breakdown?time_range=24h").json()
    assert len(bd["services"]) == 2
    assert len(bd["models"]) == 2


def test_alert_rule_crud_and_evaluation(client: TestClient):
    client.post(
        "/api/v1/events",
        json={"service": "svc-a", "model": "gpt-4o-mini", "status": "error", "latency_ms": 2500, "cost_usd": 1.0},
    )
    created = client.post(
        "/api/v1/alerts",
        json={
            "name": "High error rate",
            "metric": "error_rate",
            "condition": "gt",
            "threshold": 5.0,
            "severity": "critical",
        },
    )
    assert created.status_code == 201
    rule = created.json()
    assert rule["status"] == "firing"

    updated = client.patch(f"/api/v1/alerts/{rule['id']}", json={"enabled": False})
    assert updated.status_code == 200
    assert updated.json()["status"] == "normal"

    deleted = client.delete(f"/api/v1/alerts/{rule['id']}")
    assert deleted.status_code == 204


def test_ingest_api_key_enforcement(client: TestClient, monkeypatch):
    monkeypatch.setenv("INGEST_API_KEYS", "secret-ingest-key-123")
    get_settings.cache_clear()
    try:
        unauth = client.post("/api/v1/events", json={"service": "s", "name": "n"})
        assert unauth.status_code == 401

        auth = client.post(
            "/api/v1/events",
            headers={"X-API-Key": "secret-ingest-key-123"},
            json={"service": "s", "name": "n"},
        )
        assert auth.status_code == 200
        assert auth.json()["accepted"] is True
    finally:
        monkeypatch.delenv("INGEST_API_KEYS", raising=False)
        get_settings.cache_clear()


def test_demo_seed_and_ai_insights(client: TestClient):
    seed = client.post("/api/v1/demo/seed")
    assert seed.status_code == 200
    assert seed.json()["created"] == 180

    insights = client.post("/api/v1/ai/insights")
    assert insights.status_code == 200
    assert insights.json()["source"] == "local-diagnostics"
    assert "Executive diagnosis" in insights.json()["insight"]


def test_alembic_upgrade_and_downgrade(tmp_path):
    api_dir = Path(__file__).resolve().parents[1]
    alembic_exe = Path(sys.executable).parent / "alembic"
    db_path = tmp_path / "alembic_test.db"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{db_path}"

    up = subprocess.run([str(alembic_exe), "upgrade", "head"], cwd=api_dir, env=env, capture_output=True, text=True)
    assert up.returncode == 0, up.stderr

    down = subprocess.run([str(alembic_exe), "downgrade", "base"], cwd=api_dir, env=env, capture_output=True, text=True)
    assert down.returncode == 0, down.stderr

    up2 = subprocess.run([str(alembic_exe), "upgrade", "head"], cwd=api_dir, env=env, capture_output=True, text=True)
    assert up2.returncode == 0, up2.stderr

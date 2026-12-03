import json
import sys
from collections import defaultdict
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.core.database import Base, get_db
from app.core.rate_limit import rate_limiter
from app.main import app
from app.models.telemetry import Event
from app.services import queue as queue_service


class FakePipeline:
    def __init__(self, r):
        self.r = r
        self.ops = []

    def rpush(self, key, val):
        self.ops.append((key, val))

    def execute(self):
        for k, v in self.ops:
            self.r.rpush(k, v)
        self.ops.clear()


class FakeRedis:
    def __init__(self):
        self.lists = defaultdict(list)

    def ping(self):
        return True

    def llen(self, key):
        return len(self.lists[key])

    def rpush(self, key, val):
        self.lists[key].append(val)
        return len(self.lists[key])

    def lpop(self, key):
        if not self.lists[key]:
            return None
        return self.lists[key].pop(0)

    def lrange(self, key, start, end):
        return self.lists[key][start : end + 1]

    def pipeline(self):
        return FakePipeline(self)


@pytest.fixture()
def db_and_client(tmp_path):
    rate_limiter.reset()
    db_file = tmp_path / "test_phase3.db"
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
        yield tc, TestingSessionLocal
    app.dependency_overrides.clear()
    test_engine.dispose()


def test_async_ingest_worker_and_dlq_replay(db_and_client, monkeypatch):
    client, SessionLocal = db_and_client
    fake_redis = FakeRedis()
    monkeypatch.setattr("app.routes.events.get_redis_client", lambda: fake_redis)

    # Enqueue batch asynchronously
    res = client.post(
        "/api/v1/events/batch/async",
        json={
            "events": [
                {"service": "rag-bot", "name": "retrieve", "model": "gpt-4o-mini", "latency_ms": 120},
                {"service": "rag-bot", "name": "answer", "model": "gpt-4.1", "latency_ms": 450},
            ]
        },
    )
    assert res.status_code == 202
    assert res.json()["queued"] is True
    assert res.json()["count"] == 2

    stats = client.get("/api/v1/events/queue/stats").json()
    assert stats["queue_depth"] == 2

    # Process queue with worker
    db = SessionLocal()
    try:
        processed = queue_service.process_queue_once(fake_redis, db, batch_size=10)
        assert processed["processed"] == 2
        assert len(db.scalars(select(Event)).all()) == 2

        # Push a malformed job -> goes straight to DLQ
        fake_redis.rpush(queue_service.INGEST_QUEUE_KEY, "{bad-json")
        dlq_res = queue_service.process_queue_once(fake_redis, db, batch_size=10)
        assert dlq_res["dlq"] == 1
        assert fake_redis.llen(queue_service.INGEST_DLQ_KEY) == 1

        dlq_list = client.get("/api/v1/events/queue/dlq").json()
        assert len(dlq_list["items"]) == 1

        replay = client.post("/api/v1/events/queue/dlq/replay").json()
        assert replay["replayed"] == 1
        assert fake_redis.llen(queue_service.INGEST_DLQ_KEY) == 0
    finally:
        db.close()


def test_backpressure_and_rate_limiting(db_and_client, monkeypatch):
    client, _ = db_and_client
    fake_redis = FakeRedis()
    monkeypatch.setattr("app.routes.events.get_redis_client", lambda: fake_redis)

    # Backpressure at QUEUE_MAX_DEPTH=1
    monkeypatch.setenv("QUEUE_MAX_DEPTH", "1")
    get_settings.cache_clear()
    try:
        r1 = client.post("/api/v1/events/async", json={"service": "s", "name": "n1"})
        assert r1.status_code == 202
        r2 = client.post("/api/v1/events/async", json={"service": "s", "name": "n2"})
        assert r2.status_code == 503
    finally:
        monkeypatch.delenv("QUEUE_MAX_DEPTH", raising=False)
        get_settings.cache_clear()

    # Rate limit at RATE_LIMIT_PER_MINUTE=2
    rate_limiter.reset()
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "2")
    get_settings.cache_clear()
    try:
        assert client.post("/api/v1/events", json={"service": "s", "name": "a"}).status_code == 200
        assert client.post("/api/v1/events", json={"service": "s", "name": "b"}).status_code == 200
        limited = client.post("/api/v1/events", json={"service": "s", "name": "c"})
        assert limited.status_code == 429
        assert "Retry-After" in limited.headers
    finally:
        monkeypatch.delenv("RATE_LIMIT_PER_MINUTE", raising=False)
        get_settings.cache_clear()


def test_python_sdk_client(db_and_client, monkeypatch):
    client, SessionLocal = db_and_client
    sdk_dir = Path(__file__).resolve().parents[2] / "sdk" / "python"
    sys.path.insert(0, str(sdk_dir))
    try:
        import aetherops_sdk

        class DummyHttpxClient:
            def __init__(self, *args, **kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def post(self, url, json=None, headers=None):
                path = "/" + url.split("://", 1)[1].split("/", 1)[1]
                r = client.post(path, json=json, headers=headers)

                class Resp:
                    def __init__(self, inner):
                        self._inner = inner

                    def raise_for_status(self):
                        assert self._inner.status_code < 400, self._inner.text

                    def json(self):
                        return self._inner.json()

                return Resp(r)

        monkeypatch.setattr(aetherops_sdk.httpx, "Client", DummyHttpxClient)

        reg = client.post(
            "/api/v1/auth/register",
            json={"email": "sdk@acme.ai", "full_name": "SDK User", "password": "StrongPassword123!"},
        ).json()
        ws_id = reg["workspace"]["id"]
        key_res = client.post(
            f"/api/v1/workspaces/{ws_id}/api-keys",
            headers={"Authorization": f"Bearer {reg['access_token']}"},
            json={"name": "sdk-key"},
        ).json()

        sdk = aetherops_sdk.AetherOpsClient(
            api_key=key_res["key"], endpoint="http://localhost:8000", service="sdk-app", use_gateway=False
        )
        with sdk.span("generate_answer", model="gpt-4o-mini", provider="openai", prompt="Hi") as sp:
            sp["completion"] = "Hello!"
            sp["input_tokens"] = 10
            sp["output_tokens"] = 5
            sp["cost_usd"] = 0.0001

        sdk.track("tool_call", kind="tool", buffer=True)
        flushed = sdk.flush()
        assert flushed["accepted"] == 1

        db = SessionLocal()
        try:
            events = db.scalars(select(Event).where(Event.service == "sdk-app")).all()
            assert len(events) == 2
        finally:
            db.close()
    finally:
        sys.path.pop(0)

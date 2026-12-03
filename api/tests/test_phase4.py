import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.main import app


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_phase4.db"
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


def test_trace_explorer_timeline_compare_export_and_privacy(client: TestClient):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "trace@acme.ai", "full_name": "Trace User", "password": "StrongPassword123!"},
    ).json()
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    org_id = reg["organization"]["id"]

    # Create a privacy-restricted workspace (capture_prompts=False)
    ws_priv = client.post(
        f"/api/v1/orgs/{org_id}/workspaces",
        headers=headers,
        json={"name": "Private WS", "capture_prompts": False},
    ).json()
    priv_headers = {**headers, "X-Workspace-Id": ws_priv["id"]}

    # Multi-span trace in default workspace
    client.post(
        "/api/v1/events/batch",
        headers=headers,
        json={
            "events": [
                {
                    "service": "rag-app",
                    "provider": "openai",
                    "kind": "retrieval",
                    "name": "vector_search",
                    "model": "text-embedding-3-small",
                    "trace_id": "trace-abc",
                    "span_id": "span-1",
                    "latency_ms": 80,
                    "input_tokens": 50,
                    "output_tokens": 0,
                    "cost_usd": 0.0001,
                },
                {
                    "service": "rag-app",
                    "provider": "openai",
                    "kind": "llm",
                    "name": "generate_answer",
                    "model": "gpt-4o-mini",
                    "trace_id": "trace-abc",
                    "span_id": "span-2",
                    "parent_span_id": "span-1",
                    "latency_ms": 420,
                    "input_tokens": 300,
                    "output_tokens": 120,
                    "cost_usd": 0.002,
                    "prompt": "Secret prompt",
                    "completion": "Answer",
                },
                {
                    "service": "rag-app",
                    "provider": "anthropic",
                    "kind": "llm",
                    "name": "generate_answer",
                    "model": "claude-3.5-sonnet",
                    "trace_id": "trace-xyz",
                    "span_id": "span-3",
                    "latency_ms": 900,
                    "input_tokens": 500,
                    "output_tokens": 200,
                    "cost_usd": 0.01,
                },
            ]
        },
    )

    tl = client.get("/api/v1/traces/trace-abc", headers=headers)
    assert tl.status_code == 200
    assert tl.json()["span_count"] == 2
    assert tl.json()["total_latency_ms"] == 500.0
    assert tl.json()["spans"][0]["prompt"] is None or tl.json()["spans"][1]["prompt"] == "Secret prompt"

    cmp_res = client.get("/api/v1/traces/compare?left=trace-abc&right=trace-xyz", headers=headers)
    assert cmp_res.status_code == 200
    assert cmp_res.json()["delta"]["latency_ms"] == 400.0

    csv_res = client.get("/api/v1/traces/export?format=csv", headers=headers)
    assert csv_res.status_code == 200
    assert "trace-abc" in csv_res.text

    # In private workspace, prompts must be masked
    client.post(
        "/api/v1/events",
        headers=priv_headers,
        json={"service": "priv-svc", "name": "call", "trace_id": "trace-priv", "prompt": "top secret"},
    )
    priv_tl = client.get("/api/v1/traces/trace-priv", headers=priv_headers).json()
    assert priv_tl["spans"][0]["prompt"] == "[MASKED_BY_WORKSPACE_POLICY]"


def test_versioned_pricing_model_analytics_and_costs(client: TestClient):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "cost@acme.ai", "full_name": "Cost User", "password": "StrongPassword123!"},
    ).json()
    headers = {"Authorization": f"Bearer {reg['access_token']}"}

    # Create v1 pricing for gpt-4o-mini
    p1 = client.post(
        "/api/v1/models/pricing",
        headers=headers,
        json={"provider": "openai", "model": "gpt-4o-mini", "input_cost_per_1k": 0.001, "output_cost_per_1k": 0.002},
    )
    assert p1.status_code == 201
    assert p1.json()["version"] == 1

    # Ingest event 1 with cost_usd=0 -> uses v1 (1000 in * 0.001 + 500 out * 0.002 = 0.002)
    e1 = client.post(
        "/api/v1/events",
        headers=headers,
        json={"service": "svc", "provider": "openai", "model": "gpt-4o-mini", "name": "c1", "input_tokens": 1000, "output_tokens": 500, "latency_ms": 200},
    ).json()
    e1_detail = client.get(f"/api/v1/events/{e1['id']}", headers=headers).json()
    assert e1_detail["cost_usd"] == 0.002

    # Create v2 pricing (10x higher)
    p2 = client.post(
        "/api/v1/models/pricing",
        headers=headers,
        json={"provider": "openai", "model": "gpt-4o-mini", "input_cost_per_1k": 0.01, "output_cost_per_1k": 0.02},
    )
    assert p2.status_code == 201
    assert p2.json()["version"] == 2

    # Ingest event 2 -> uses v2 (0.02), while event 1 remains 0.002
    e2 = client.post(
        "/api/v1/events",
        headers=headers,
        json={"service": "svc", "provider": "openai", "model": "gpt-4o-mini", "name": "c2", "input_tokens": 1000, "output_tokens": 500, "latency_ms": 400},
    ).json()
    assert client.get(f"/api/v1/events/{e1['id']}", headers=headers).json()["cost_usd"] == 0.002
    assert client.get(f"/api/v1/events/{e2['id']}", headers=headers).json()["cost_usd"] == 0.02

    # Model analytics
    ma = client.get("/api/v1/models/analytics", headers=headers).json()
    assert len(ma) == 1
    assert ma[0]["requests"] == 2
    assert ma[0]["p95_latency_ms"] == 400.0
    assert ma[0]["cost_usd"] == 0.022

    # Cost summary & budget alert
    cs = client.get("/api/v1/costs/summary", headers=headers).json()
    assert cs["total_spend_usd"] == 0.022
    assert cs["total_tokens"] == 3000

    b_res = client.put(
        "/api/v1/costs/budget",
        headers=headers,
        json={"monthly_limit_usd": 0.02, "alert_threshold_pct": 80.0},
    )
    assert b_res.status_code == 200
    assert b_res.json()["alert_triggered"] is True

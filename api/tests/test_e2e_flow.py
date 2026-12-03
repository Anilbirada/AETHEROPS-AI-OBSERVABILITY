import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.main import app


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_e2e.db"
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


def test_full_enterprise_e2e_workflow_and_tenant_isolation(client: TestClient):
    # 1. Register user A (auto-creates org + default workspace)
    reg_a = client.post(
        "/api/v1/auth/register",
        json={"email": "e2e_a@acme.ai", "full_name": "Alice E2E", "password": "StrongPassword123!", "organization_name": "Acme E2E"},
    ).json()
    h_a = {"Authorization": f"Bearer {reg_a['access_token']}"}

    # 2. Create additional organization & workspace
    org2 = client.post("/api/v1/orgs", headers=h_a, json={"name": "Acme Labs"}).json()
    ws = client.post(f"/api/v1/orgs/{org2['id']}/workspaces", headers=h_a, json={"name": "Staging"}).json()
    h_ws = {**h_a, "X-Workspace-Id": ws["id"]}

    # 3. Generate workspace API key
    key_res = client.post(f"/api/v1/workspaces/{ws['id']}/api-keys", headers=h_a, json={"name": "e2e-key"}).json()
    raw_key = key_res["key"]

    # 4. Connect AI app & send telemetry (with PII to verify redaction)
    ing = client.post(
        "/api/v1/events",
        headers={"X-API-Key": raw_key},
        json={
            "service": "support-ai",
            "environment": "staging",
            "provider": "openai",
            "model": "gpt-4o-mini",
            "name": "answer_ticket",
            "status": "error",
            "latency_ms": 2800.0,
            "input_tokens": 400,
            "output_tokens": 120,
            "cost_usd": 0.004,
            "trace_id": "e2e-trace-1",
            "prompt": "User email alice@acme.ai",
            "error_message": "Timeout",
        },
    )
    assert ing.status_code == 200

    # 5. View traces & dashboard metrics
    ov = client.get("/api/v1/overview", headers=h_ws).json()
    assert ov["requests"] == 1
    assert ov["error_rate"] == 100.0
    tl = client.get("/api/v1/traces/e2e-trace-1", headers=h_ws).json()
    assert "[REDACTED_EMAIL]" in tl["spans"][0]["prompt"]

    # 6. Run AI analysis
    ai = client.post("/api/v1/ai/insights", headers=h_ws).json()
    assert ai["severity"] == "critical"

    # 7. Create notification channel + alert rule, trigger alert, verify incident + notification
    ch = client.post(
        "/api/v1/notifications/channels",
        headers=h_ws,
        json={"name": "Ops Email", "channel_type": "email", "target": "ops@acme.ai"},
    ).json()
    client.post(
        "/api/v1/alerts",
        headers=h_ws,
        json={"name": "High err", "metric": "error_rate", "condition": "gt", "threshold": 5.0, "notification_channels": [ch["id"]]},
    )
    ev = client.post("/api/v1/alerts/evaluate", headers=h_ws).json()
    assert ev["incidents_created"] == 1
    assert ev["notifications_dispatched"] == 1

    # 8. Run real evaluation suite
    ds = client.post("/api/v1/evaluations/datasets", headers=h_ws, json={"name": "E2E DS"}).json()
    client.post(
        f"/api/v1/evaluations/datasets/{ds['id']}/cases",
        headers=h_ws,
        json={"input_prompt": "Hi", "expected_output": "Hello there", "required_keywords": ["Hello"]},
    )
    st = client.post("/api/v1/evaluations/suites", headers=h_ws, json={"dataset_id": ds["id"], "name": "E2E Suite"}).json()
    run = client.post(f"/api/v1/evaluations/suites/{st['id']}/run", headers=h_ws, json={}).json()
    assert run["passed_cases"] == 1

    # 9. Export CSV report
    csv_res = client.get("/api/v1/traces/export?format=csv", headers=h_ws)
    assert csv_res.status_code == 200
    assert "e2e-trace-1" in csv_res.text

    # 10. Verify another tenant cannot access Tenant A's workspace/data
    reg_b = client.post(
        "/api/v1/auth/register",
        json={"email": "e2e_b@beta.ai", "full_name": "Bob E2E", "password": "StrongPassword123!"},
    ).json()
    assert client.get("/api/v1/overview", headers={"Authorization": f"Bearer {reg_b['access_token']}", "X-Workspace-Id": ws["id"]}).status_code == 403

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.main import app


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_phase6.db"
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


def test_ssrf_protection_alert_evaluation_dedup_and_incident_lifecycle(client: TestClient):
    t1 = client.post(
        "/api/v1/auth/register",
        json={"email": "ops@acme.ai", "full_name": "Ops User", "password": "StrongPassword123!"},
    ).json()
    t2 = client.post(
        "/api/v1/auth/register",
        json={"email": "other@beta.ai", "full_name": "Other User", "password": "StrongPassword123!"},
    ).json()
    h1 = {"Authorization": f"Bearer {t1['access_token']}"}
    h2 = {"Authorization": f"Bearer {t2['access_token']}"}

    # SSRF protection must block localhost, private IPs, and cloud metadata IPs
    for bad_url in [
        "http://127.0.0.1:8080/hook",
        "http://localhost:9000/hook",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/internal",
    ]:
        res = client.post(
            "/api/v1/notifications/channels",
            headers=h1,
            json={"name": "Bad Hook", "channel_type": "webhook", "target": bad_url},
        )
        assert res.status_code == 400, f"Expected 400 for {bad_url}"

    # Create email notification channel
    ch = client.post(
        "/api/v1/notifications/channels",
        headers=h1,
        json={"name": "SRE On-Call", "channel_type": "email", "target": "oncall@acme.ai"},
    )
    assert ch.status_code == 201
    ch_id = ch.json()["id"]

    # Create error event & alert rule
    client.post(
        "/api/v1/events",
        headers=h1,
        json={"service": "checkout-ai", "name": "pay", "status": "error", "latency_ms": 3000},
    )
    rule = client.post(
        "/api/v1/alerts",
        headers=h1,
        json={
            "name": "Error spike",
            "metric": "error_rate",
            "condition": "gt",
            "threshold": 5.0,
            "severity": "critical",
            "cooldown_minutes": 30,
            "notification_channels": [ch_id],
        },
    )
    assert rule.status_code == 201

    # Evaluate alerts -> creates 1 incident and dispatches 1 notification
    ev1 = client.post("/api/v1/alerts/evaluate", headers=h1).json()
    assert ev1["incidents_created"] == 1
    assert ev1["notifications_dispatched"] == 1
    inc_id = ev1["incident_ids"][0]

    # Second evaluation must deduplicate
    ev2 = client.post("/api/v1/alerts/evaluate", headers=h1).json()
    assert ev2["incidents_created"] == 0
    assert ev2["deduplicated"] == 1

    # Verify notification attempt recorded
    attempts = client.get("/api/v1/notifications/attempts", headers=h1).json()
    assert len(attempts) == 1
    assert attempts[0]["status"] == "delivered"

    # Incident lifecycle: acknowledge -> assign -> investigate -> resolve -> reopen
    assert client.post(f"/api/v1/incidents/{inc_id}/acknowledge", headers=h1, json={}).json()["status"] == "acknowledged"
    assert client.post(f"/api/v1/incidents/{inc_id}/assign", headers=h1, json={"assigned_to": "ops@acme.ai"}).json()["assigned_to"] == "ops@acme.ai"
    assert client.post(f"/api/v1/incidents/{inc_id}/investigate", headers=h1, json={"notes": "Checking logs"}).json()["status"] == "investigating"
    assert client.post(f"/api/v1/incidents/{inc_id}/resolve", headers=h1, json={"notes": "Fixed"}).json()["status"] == "resolved"
    assert client.post(f"/api/v1/incidents/{inc_id}/reopen", headers=h1, json={}).json()["status"] == "reopened"

    # Tenant 2 cannot see or modify Tenant 1's incidents
    assert client.get("/api/v1/incidents", headers=h2).json() == []
    assert client.post(f"/api/v1/incidents/{inc_id}/acknowledge", headers=h2, json={}).status_code == 404

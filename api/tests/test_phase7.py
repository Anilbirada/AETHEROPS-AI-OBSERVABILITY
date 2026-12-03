from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.main import app


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_phase7.db"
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


def test_real_evaluation_engine_and_case_results(client: TestClient):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "eval@acme.ai", "full_name": "Eval User", "password": "StrongPassword123!"},
    ).json()
    h = {"Authorization": f"Bearer {reg['access_token']}"}

    ds = client.post("/api/v1/evaluations/datasets", headers=h, json={"name": "Support QA"}).json()
    c1 = client.post(
        f"/api/v1/evaluations/datasets/{ds['id']}/cases",
        headers=h,
        json={
            "input_prompt": "How do I reset my password?",
            "expected_output": "Click forgot password on the login page to reset your password.",
            "context": "Users can reset their password via the forgot password link on login.",
            "required_keywords": ["forgot", "password", "login"],
            "forbidden_keywords": ["hack"],
        },
    ).json()
    c2 = client.post(
        f"/api/v1/evaluations/datasets/{ds['id']}/cases",
        headers=h,
        json={
            "input_prompt": "What is our refund policy?",
            "expected_output": "Full refunds within 30 days.",
            "required_keywords": ["refund", "30 days"],
            "forbidden_keywords": ["never"],
        },
    ).json()

    suite = client.post(
        "/api/v1/evaluations/suites",
        headers=h,
        json={"dataset_id": ds["id"], "name": "Support Regression", "model": "gpt-4o-mini"},
    ).json()

    run = client.post(
        f"/api/v1/evaluations/suites/{suite['id']}/run",
        headers=h,
        json={
            "responses": {
                c1["id"]: "Use the forgot password link on the login page.",
                c2["id"]: "We never give refunds.",  # triggers forbidden keyword & misses 30 days
            }
        },
    )
    assert run.status_code == 200
    rdata = run.json()
    assert rdata["total_cases"] == 2
    assert rdata["passed_cases"] == 1
    assert rdata["safety"] == 50.0

    results = client.get(f"/api/v1/evaluations/runs/{rdata['id']}/results", headers=h).json()
    assert len(results) == 2
    assert results[0]["passed"] is True
    assert results[1]["passed"] is False


def test_service_monitoring_environments_and_stale_health(client: TestClient):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "svc@acme.ai", "full_name": "Svc User", "password": "StrongPassword123!"},
    ).json()
    h = {"Authorization": f"Bearer {reg['access_token']}"}

    stale_ts = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
    client.post(
        "/api/v1/events/batch",
        headers=h,
        json={
            "events": [
                {"service": "prod-bot", "environment": "production", "provider": "openai", "model": "gpt-4o-mini", "name": "chat", "status": "ok", "latency_ms": 200},
                {"service": "staging-bot", "environment": "staging", "provider": "anthropic", "model": "claude-3.5-sonnet", "name": "chat", "status": "error", "latency_ms": 3000},
                {"service": "old-bot", "environment": "development", "model": "llama-3.1-70b", "name": "chat", "status": "ok", "latency_ms": 150, "timestamp": stale_ts},
            ]
        },
    )

    all_svcs = client.get("/api/v1/services", headers=h).json()
    by_name = {s["service"]: s for s in all_svcs}
    assert by_name["prod-bot"]["status"] == "healthy"
    assert by_name["staging-bot"]["status"] == "degraded"
    assert by_name["old-bot"]["status"] == "stale"

    prod_only = client.get("/api/v1/services?environment=production", headers=h).json()
    assert len(prod_only) == 1
    assert prod_only[0]["service"] == "prod-bot"

    # Profile update & platform health
    prof = client.put("/api/v1/profile", headers=h, json={"full_name": "Updated Svc User"})
    assert prof.status_code == 200
    assert prof.json()["full_name"] == "Updated Svc User"

    adm = client.get("/api/v1/admin/health").json()
    assert adm["database"] == "healthy"

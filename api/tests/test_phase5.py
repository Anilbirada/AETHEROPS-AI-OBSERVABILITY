import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.main import app


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_phase5.db"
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


def test_anomaly_detection_structured_insights_and_history_isolation(client: TestClient):
    t1 = client.post(
        "/api/v1/auth/register",
        json={"email": "sre1@acme.ai", "full_name": "SRE 1", "password": "StrongPassword123!"},
    ).json()
    t2 = client.post(
        "/api/v1/auth/register",
        json={"email": "sre2@beta.ai", "full_name": "SRE 2", "password": "StrongPassword123!"},
    ).json()
    h1 = {"Authorization": f"Bearer {t1['access_token']}"}
    h2 = {"Authorization": f"Bearer {t2['access_token']}"}

    # Seed failing/slow events in Tenant 1
    client.post(
        "/api/v1/events/batch",
        headers=h1,
        json={
            "events": [
                {"service": "claims-agent", "model": "gpt-4.1", "name": "classify", "status": "error", "latency_ms": 3200, "error_message": "Provider timeout"},
                {"service": "claims-agent", "model": "gpt-4.1", "name": "classify", "status": "error", "latency_ms": 3500, "error_message": "Provider timeout"},
                {"service": "claims-agent", "model": "gpt-4o-mini", "name": "summarize", "status": "ok", "latency_ms": 400},
            ]
        },
    )

    anom = client.get("/api/v1/ai/anomalies", headers=h1)
    assert anom.status_code == 200
    adata = anom.json()
    assert adata["severity"] == "critical"
    assert "claims-agent" in adata["affected_services"]
    assert any(a["type"] == "repeated_error" for a in adata["anomalies"])

    ins = client.post("/api/v1/ai/insights", headers=h1)
    assert ins.status_code == 200
    idata = ins.json()
    assert idata["source"] == "local-diagnostics"
    assert idata["severity"] == "critical"
    assert "evidence" in idata
    assert "hypotheses" in idata["insight"].lower()

    # History visible to Tenant 1, isolated from Tenant 2
    hist1 = client.get("/api/v1/ai/insights/history", headers=h1).json()
    assert len(hist1) == 1
    assert hist1[0]["id"] == idata["id"]

    hist2 = client.get("/api/v1/ai/insights/history", headers=h2).json()
    assert len(hist2) == 0

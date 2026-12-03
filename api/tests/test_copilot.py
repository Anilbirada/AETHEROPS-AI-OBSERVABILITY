import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.main import app


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_copilot.db"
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


def test_copilot_ask_compliance_and_seeded_admin_login(client: TestClient):
    seed = client.post("/api/v1/demo/seed")
    assert seed.status_code == 200

    # Login with seeded default admin credentials
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@aetherops.ai", "password": "AetherOps@2026!"},
    )
    assert login.status_code == 200
    assert "access_token" in login.json()

    # Ingest event with PII so compliance catches it
    client.post(
        "/api/v1/events",
        json={"service": "support-ai", "name": "chat", "model": "gpt-4o-mini", "prompt": "Email me at test@acme.ai"},
    )

    comp = client.get("/api/v1/ai/compliance").json()
    assert comp["redact_pii_enabled"] is True
    assert comp["redacted_events_count"] >= 1

    ask_fail = client.post("/api/v1/ai/ask", json={"question": "Which agents have recent failures?", "context": "all"})
    assert ask_fail.status_code == 200
    assert "Reliability & Failure Summary" in ask_fail.json()["answer"]

    ask_pii = client.post("/api/v1/ai/ask", json={"question": "Check PII compliance", "context": "all"})
    assert ask_pii.status_code == 200
    assert "Compliance & PII Summary" in ask_pii.json()["answer"]

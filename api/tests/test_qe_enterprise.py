import http.server
import os
import socketserver
import threading
import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./test_qe_enterprise.db"
os.environ["AUTO_CREATE_TABLES"] = "true"
os.environ["DISABLE_BG_DETECTOR"] = "true"
os.environ["AUTH_REQUIRED"] = "false"

from app.core.config import get_settings
from app.core.database import Base, engine
from app.main import app


@pytest.fixture(autouse=True)
def reset_db():
    get_settings.cache_clear()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture()
def client():
    with TestClient(app) as tc:
        yield tc


@pytest.fixture()
def target_server():
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/health":
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"status":"ok"}')
            else:
                self.send_response(500)
                self.end_headers()
                self.wfile.write(b"internal error")

        def log_message(self, format, *args):
            pass

    with socketserver.TCPServer(("127.0.0.1", 0), Handler) as httpd:
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        yield f"http://127.0.0.1:{port}"
        httpd.shutdown()


def test_qe_end_to_end_workflows_and_tenant_isolation(client: TestClient, target_server: str):
    # 1. Register Org A user & login
    reg_a = client.post(
        "/api/v1/auth/register",
        json={"email": "qa-a@acme.ai", "password": "Password123!", "full_name": "QA Lead A", "organization_name": "Acme QE"},
    )
    assert reg_a.status_code == 201
    tok_a = reg_a.json()["access_token"]
    ws_a = reg_a.json()["workspace"]["id"]
    hdr_a = {"Authorization": f"Bearer {tok_a}", "X-Workspace-Id": ws_a}

    # 2. Register Application & check health
    app_r = client.post(
        "/api/v1/qe/applications",
        headers=hdr_a,
        json={"name": "Demo Service", "app_type": "rest_api", "base_url": f"{target_server}/health", "environment": "staging"},
    )
    assert app_r.status_code == 201
    app_id = app_r.json()["id"]

    hc = client.post(f"/api/v1/qe/applications/{app_id}/health-check", headers=hdr_a)
    assert hc.status_code == 200
    assert hc.json()["health_status"] == "healthy"

    # 3. Create Test Project, Suite & Automated + Manual Test Cases
    proj = client.post("/api/v1/qe/projects", headers=hdr_a, json={"name": "Release 1.4 QA", "application_id": app_id})
    assert proj.status_code == 201

    suite = client.post(
        "/api/v1/qe/suites",
        headers=hdr_a,
        json={"name": "API Regression", "project_id": proj.json()["id"], "application_id": app_id, "suite_type": "automated_api", "target_url": target_server},
    )
    assert suite.status_code == 201
    suite_id = suite.json()["id"]

    tc_pass = client.post(
        "/api/v1/qe/cases",
        headers=hdr_a,
        json={
            "suite_id": suite_id,
            "module": "Health",
            "scenario": "Health returns 200",
            "steps": ["GET /health"],
            "expected_result": "HTTP 200",
            "automation_type": "http_check",
            "request_spec": {"method": "GET", "path": "/health", "expected_status": 200},
        },
    )
    assert tc_pass.status_code == 201

    tc_fail = client.post(
        "/api/v1/qe/cases",
        headers=hdr_a,
        json={
            "suite_id": suite_id,
            "module": "Checkout",
            "scenario": "Broken endpoint returns 200",
            "steps": ["GET /broken"],
            "expected_result": "HTTP 200",
            "automation_type": "http_check",
            "request_spec": {"method": "GET", "path": "/broken", "expected_status": 200},
        },
    )
    assert tc_fail.status_code == 201

    # 4. Execute Automated Suite -> 1 PASS, 1 FAIL, auto-creates BUG-001
    run = client.post(f"/api/v1/qe/suites/{suite_id}/execute", headers=hdr_a)
    assert run.status_code == 200
    assert run.json()["passed_cases"] == 1
    assert run.json()["failed_cases"] == 1

    # 5. Browser probe honestly reports blocked or completed (never fake)
    probe = client.post(
        "/api/v1/qe/browser/probe",
        headers=hdr_a,
        json={"target_url": f"{target_server}/health", "environment": "staging"},
    )
    assert probe.status_code == 200
    assert probe.json()["status"] in ("blocked", "completed", "failed")

    # 6. Verify auto-created defect, run AI RCA, propose & approve fix, resolve defect
    defects = client.get("/api/v1/qe/defects", headers=hdr_a).json()
    assert len(defects) >= 1
    bug_id = defects[0]["id"]

    rca = client.post(f"/api/v1/qe/defects/{bug_id}/analyze-rca", headers=hdr_a)
    assert rca.status_code == 200
    assert "confirmed_facts" in rca.json()

    prop = client.post(f"/api/v1/qe/defects/{bug_id}/fix-proposal", headers=hdr_a)
    assert prop.status_code == 201
    assert prop.json()["status"] == "pending_approval"

    dec = client.post(f"/api/v1/qe/fix-proposals/{prop.json()['id']}/decision", headers=hdr_a, json={"decision": "approved"})
    assert dec.status_code == 200
    assert dec.json()["status"] == "approved"

    # Release gate should be blocked while open P1 defect exists
    rel_blocked = client.post("/api/v1/qe/releases", headers=hdr_a, json={"version": "v1.4.0", "min_pass_rate": 40.0})
    assert rel_blocked.status_code == 201
    assert rel_blocked.json()["gate_ready"] is False

    # Close defect -> re-evaluate release gate -> READY
    client.patch(f"/api/v1/qe/defects/{bug_id}", headers=hdr_a, json={"status": "Verified"})
    rel_ok = client.post(f"/api/v1/qe/releases/{rel_blocked.json()['id']}/evaluate", headers=hdr_a)
    assert rel_ok.status_code == 200
    assert rel_ok.json()["gate_ready"] is True

    # 7. Performance test + production safety guardrail
    prod_block = client.post(
        "/api/v1/qe/performance/run",
        headers=hdr_a,
        json={"target_url": f"{target_server}/health", "environment": "production", "virtual_users": 2, "duration_seconds": 1},
    )
    assert prod_block.status_code == 403

    perf = client.post(
        "/api/v1/qe/performance/run",
        headers=hdr_a,
        json={"target_url": f"{target_server}/health", "environment": "staging", "virtual_users": 2, "duration_seconds": 1},
    )
    assert perf.status_code == 201
    assert perf.json()["total_requests"] >= 1

    # 8. Security scan
    sec = client.post(
        "/api/v1/qe/security/scan",
        headers=hdr_a,
        json={"target_url": f"{target_server}/health", "environment": "staging"},
    )
    assert sec.status_code == 201
    assert sec.json()["total_findings"] >= 1

    # 9. QA Report & CSV Export & Monitoring
    rep = client.get("/api/v1/qe/reports/summary", headers=hdr_a)
    assert rep.status_code == 200
    csv_r = client.get("/api/v1/qe/reports/export.csv", headers=hdr_a)
    assert csv_r.status_code == 200
    assert "BUG-001" in csv_r.text

    rum = client.post("/api/v1/monitoring/rum", headers=hdr_a, json={"event_type": "js_error", "page_url": "http://localhost:5173", "message": "Test error"})
    assert rum.status_code == 201
    assert client.get("/api/v1/monitoring/frontend", headers=hdr_a).json()["js_errors"] == 1
    assert client.get("/api/v1/monitoring/infrastructure").json()["database_status"] == "healthy"

    # 10. Multi-tenant isolation: Org B cannot see Org A's applications or defects
    reg_b = client.post(
        "/api/v1/auth/register",
        json={"email": "qa-b@beta.ai", "password": "Password123!", "full_name": "QA Lead B", "organization_name": "Beta QE"},
    )
    hdr_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}", "X-Workspace-Id": reg_b.json()["workspace"]["id"]}
    assert client.get("/api/v1/qe/applications", headers=hdr_b).json() == []
    assert client.get("/api/v1/qe/defects", headers=hdr_b).json() == []

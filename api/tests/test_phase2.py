import os
import subprocess
import sys
from pathlib import Path

import pyotp
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.main import app


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_phase2.db"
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


def _register(client: TestClient, email: str, name: str, org_name: str):
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": name,
            "password": "StrongPassword123!",
            "organization_name": org_name,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_register_verify_login_refresh_rotation_and_password_reset(client: TestClient):
    reg = _register(client, "alice@acme.ai", "Alice", "Acme AI")
    access = reg["access_token"]
    refresh = reg["refresh_token"]
    verify_tok = reg["verification_token"]

    # Verify email
    v_res = client.post("/api/v1/auth/verify-email", json={"token": verify_tok})
    assert v_res.status_code == 200
    assert v_res.json()["verified"] is True

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"})
    assert me.status_code == 200
    assert me.json()["is_verified"] is True
    assert len(me.json()["organizations"]) == 1

    # Refresh token rotation
    ref_res = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert ref_res.status_code == 200
    new_refresh = ref_res.json()["refresh_token"]
    assert new_refresh != refresh

    # Reusing the old refresh token must fail & revoke active sessions
    reuse = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert reuse.status_code == 401

    after_reuse = client.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh})
    assert after_reuse.status_code == 401

    # Forgot & reset password
    fp = client.post("/api/v1/auth/forgot-password", json={"email": "alice@acme.ai"})
    assert fp.status_code == 200
    reset_tok = fp.json()["reset_token"]
    rp = client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_tok, "new_password": "NewStrongPassword456!"},
    )
    assert rp.status_code == 200

    # Login with new password
    login = client.post("/api/v1/auth/login", json={"email": "alice@acme.ai", "password": "NewStrongPassword456!"})
    assert login.status_code == 200
    assert "access_token" in login.json()


def test_mfa_setup_enable_and_login(client: TestClient):
    reg = _register(client, "mfa@acme.ai", "MFA User", "MFA Org")
    headers = {"Authorization": f"Bearer {reg['access_token']}"}

    setup = client.post("/api/v1/auth/mfa/setup", headers=headers)
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    code = pyotp.TOTP(secret).now()

    enable = client.post("/api/v1/auth/mfa/enable", headers=headers, json={"code": code})
    assert enable.status_code == 200

    # Login without MFA code must fail
    no_code = client.post("/api/v1/auth/login", json={"email": "mfa@acme.ai", "password": "StrongPassword123!"})
    assert no_code.status_code == 401

    # Login with valid MFA code succeeds
    with_code = client.post(
        "/api/v1/auth/login",
        json={"email": "mfa@acme.ai", "password": "StrongPassword123!", "mfa_code": pyotp.TOTP(secret).now()},
    )
    assert with_code.status_code == 200


def test_tenant_isolation_and_rbac_and_api_keys(client: TestClient):
    tenant_a = _register(client, "owner_a@alpha.ai", "Owner A", "Alpha Org")
    tenant_b = _register(client, "owner_b@beta.ai", "Owner B", "Beta Org")
    viewer_user = _register(client, "viewer@alpha.ai", "Viewer A", "Viewer Personal Org")

    headers_a = {"Authorization": f"Bearer {tenant_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {tenant_b['access_token']}"}
    ws_a = tenant_a["workspace"]["id"]
    org_a = tenant_a["organization"]["id"]

    # Create API key in Tenant A workspace
    key_res = client.post(
        f"/api/v1/workspaces/{ws_a}/api-keys",
        headers=headers_a,
        json={"name": "prod-ingest", "environment": "production"},
    )
    assert key_res.status_code == 201
    raw_key = key_res.json()["key"]
    key_id = key_res.json()["id"]

    # Ingest event using Tenant A's API key
    ev_res = client.post(
        "/api/v1/events",
        headers={"X-API-Key": raw_key},
        json={"service": "alpha-bot", "name": "chat", "model": "gpt-4o-mini", "latency_ms": 250, "cost_usd": 0.05},
    )
    assert ev_res.status_code == 200
    ev_id = ev_res.json()["id"]

    # Tenant A sees the event and metrics
    ov_a = client.get("/api/v1/overview", headers=headers_a).json()
    assert ov_a["requests"] == 1

    # Tenant B must NOT see Tenant A's event, overview, or spoof X-Workspace-Id
    ov_b = client.get("/api/v1/overview", headers=headers_b).json()
    assert ov_b["requests"] == 0

    spoof = client.get(
        "/api/v1/overview",
        headers={"Authorization": f"Bearer {tenant_b['access_token']}", "X-Workspace-Id": ws_a},
    )
    assert spoof.status_code == 403

    ev_b = client.get(f"/api/v1/events/{ev_id}", headers=headers_b)
    assert ev_b.status_code == 404

    # Invite viewer_user into Alpha Org as viewer
    inv = client.post(
        f"/api/v1/orgs/{org_a}/members",
        headers=headers_a,
        json={"email": "viewer@alpha.ai", "role": "viewer"},
    )
    assert inv.status_code == 201

    # Viewer can read Alpha workspace overview, but CANNOT ingest or create API keys
    viewer_read = client.get(
        "/api/v1/overview",
        headers={"Authorization": f"Bearer {viewer_user['access_token']}", "X-Workspace-Id": ws_a},
    )
    assert viewer_read.status_code == 200
    assert viewer_read.json()["requests"] == 1

    viewer_ingest = client.post(
        "/api/v1/events",
        headers={"Authorization": f"Bearer {viewer_user['access_token']}", "X-Workspace-Id": ws_a},
        json={"service": "alpha-bot", "name": "hack"},
    )
    assert viewer_ingest.status_code == 403

    # Rotate API key: old key immediately stops working, new key works
    rot = client.post(f"/api/v1/workspaces/{ws_a}/api-keys/{key_id}/rotate", headers=headers_a)
    assert rot.status_code == 200
    new_key = rot.json()["key"]

    old_try = client.post("/api/v1/events", headers={"X-API-Key": raw_key}, json={"service": "s", "name": "n"})
    assert old_try.status_code == 401

    new_try = client.post("/api/v1/events", headers={"X-API-Key": new_key}, json={"service": "s", "name": "n"})
    assert new_try.status_code == 200


def test_alembic_phase2_upgrade_and_downgrade(tmp_path):
    api_dir = Path(__file__).resolve().parents[1]
    alembic_exe = Path(sys.executable).parent / "alembic"
    db_path = tmp_path / "alembic_p2.db"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{db_path}"

    up = subprocess.run([str(alembic_exe), "upgrade", "head"], cwd=api_dir, env=env, capture_output=True, text=True)
    assert up.returncode == 0, up.stderr

    down = subprocess.run(
        [str(alembic_exe), "downgrade", "0001_initial_schema"], cwd=api_dir, env=env, capture_output=True, text=True
    )
    assert down.returncode == 0, down.stderr

    up2 = subprocess.run([str(alembic_exe), "upgrade", "head"], cwd=api_dir, env=env, capture_output=True, text=True)
    assert up2.returncode == 0, up2.stderr

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("BACKGROUND_UPLOAD_DIR", str(tmp_path / "bg_uploads"))
    db_file = tmp_path / "test_bg.db"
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


def test_background_gallery_upload_reorder_toggle_settings_and_rbac(client: TestClient):
    owner = client.post(
        "/api/v1/auth/register",
        json={"email": "bgowner@acme.ai", "full_name": "Owner", "password": "StrongPassword123!"},
    ).json()
    viewer = client.post(
        "/api/v1/auth/register",
        json={"email": "bgviewer@acme.ai", "full_name": "Viewer", "password": "StrongPassword123!"},
    ).json()
    h_owner = {"Authorization": f"Bearer {owner['access_token']}"}
    org_id = owner["organization"]["id"]
    ws_id = owner["workspace"]["id"]
    client.post(f"/api/v1/orgs/{org_id}/members", headers=h_owner, json={"email": "bgviewer@acme.ai", "role": "viewer"})
    h_viewer = {"Authorization": f"Bearer {viewer['access_token']}", "X-Workspace-Id": ws_id}

    # 1. Default 10 AI scenes are seeded automatically
    all_bgs = client.get("/api/v1/backgrounds").json()
    assert len(all_bgs["items"]) == 10
    active = client.get("/api/v1/backgrounds/active").json()
    assert len(active["items"]) == 10

    # 2. Viewer cannot modify backgrounds
    assert client.put("/api/v1/admin/backgrounds/settings", headers=h_viewer, json={"slideshow_duration_ms": 8000}).status_code == 403

    # 3. 11th active background is rejected (max 10 active)
    too_many = client.post(
        "/api/v1/admin/backgrounds",
        headers=h_owner,
        data={"display_name": "Extra", "is_active": "true"},
        files={"file": ("scene.svg", b"<svg></svg>", "image/svg+xml")},
    )
    assert too_many.status_code == 400

    # 4. Toggle one off, then upload custom SVG & verify serving + invalid extension rejection
    first_id = all_bgs["items"][0]["id"]
    tog = client.post(f"/api/v1/admin/backgrounds/{first_id}/toggle", headers=h_owner)
    assert tog.status_code == 200
    assert tog.json()["is_active"] is False

    bad_ext = client.post(
        "/api/v1/admin/backgrounds",
        headers=h_owner,
        data={"display_name": "Bad", "is_active": "true"},
        files={"file": ("bad.exe", b"MZ", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    up = client.post(
        "/api/v1/admin/backgrounds",
        headers=h_owner,
        data={"display_name": "Custom Scene", "assigned_page": "dashboard", "is_active": "true"},
        files={"file": ("custom.svg", b"<svg xmlns='http://www.w3.org/2000/svg'></svg>", "image/svg+xml")},
    )
    assert up.status_code == 201
    new_bg = up.json()
    assert client.get(new_bg["image_url"]).status_code == 200

    # 5. Reorder, update settings, and delete
    ids = [b["id"] for b in client.get("/api/v1/backgrounds").json()["items"]]
    assert client.put("/api/v1/admin/backgrounds/reorder", headers=h_owner, json={"ids": list(reversed(ids))}).status_code == 200

    cfg = client.put(
        "/api/v1/admin/backgrounds/settings",
        headers=h_owner,
        json={"slideshow_duration_ms": 12000, "transition_speed_ms": 2200, "overlay_opacity": 0.55},
    )
    assert cfg.status_code == 200
    assert cfg.json()["slideshow_duration_ms"] == 12000

    assert client.delete(f"/api/v1/admin/backgrounds/{new_bg['id']}", headers=h_owner).status_code == 204

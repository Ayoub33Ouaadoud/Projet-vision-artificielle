from __future__ import annotations

import os
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import text

from app.config import ANNOTATED_DIR
from app.database import SessionLocal, engine
from app.main import app
from app.models import Media


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def create_inspection(client: TestClient, kind: str = "check-in") -> int:
    vehicle_response = client.post("/api/vehicles", json={"vehicle_uid": f"TEST-{kind}-{uuid4().hex}", "make": "Demo", "model": "A"})
    assert vehicle_response.status_code == 201, vehicle_response.text
    vehicle_id = vehicle_response.json()["id"]
    inspection_response = client.post("/api/inspections", json={"vehicle_id": vehicle_id, "inspection_type": kind})
    assert inspection_response.status_code == 201, inspection_response.text
    return inspection_response.json()["id"]


def test_health_reports_missing_model_explicitly(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["model_status"] == "weights_missing"


def test_fresh_database_is_initialized_at_alembic_head(client: TestClient) -> None:
    with engine.connect() as connection:
        revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        tables = {row[0] for row in connection.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))}
    assert revision == "0003_auth_security"
    assert {"users", "auth_sessions"}.issubset(tables)


def test_vehicle_and_inspection_routes(client: TestClient) -> None:
    inspection_id = create_inspection(client)
    response = client.get(f"/api/inspections/{inspection_id}")
    assert response.status_code == 200
    assert response.json()["inspection_type"] == "check-in"


def test_invalid_image_is_rejected(client: TestClient) -> None:
    inspection_id = create_inspection(client)
    response = client.post(
        "/api/analysis/image", data={"inspection_id": inspection_id},
        files={"file": ("bad.png", b"not an image", "image/png")},
    )
    assert response.status_code == 400


def test_valid_image_returns_model_unavailable_without_fake_predictions(client: TestClient) -> None:
    inspection_id = create_inspection(client)
    buffer = BytesIO()
    Image.new("RGB", (32, 32), color="white").save(buffer, format="PNG")
    response = client.post(
        "/api/analysis/image", data={"inspection_id": inspection_id},
        files={"file": ("photo.png", buffer.getvalue(), "image/png")},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "model_unavailable"
    assert result["damages"] == []
    assert "aucune prédiction" in result["message"]


def test_comparison_with_different_view_is_uncertain_and_non_accusatory(client: TestClient) -> None:
    vehicle_response = client.post("/api/vehicles", json={"vehicle_uid": f"PAIR-{uuid4().hex}"})
    vehicle_id = vehicle_response.json()["id"]
    before = client.post("/api/inspections", json={"vehicle_id": vehicle_id, "inspection_type": "check-in"}).json()["id"]
    after = client.post("/api/inspections", json={"vehicle_id": vehicle_id, "inspection_type": "check-out"}).json()["id"]
    result = client.post("/api/inspections/compare", json={"checkin_inspection_id": before, "checkout_inspection_id": after}).json()
    assert result["human_review_required"] is True
    assert "ne constitue jamais une preuve" in result["liability_statement"]


def test_dashboard_is_database_backed(client: TestClient) -> None:
    before = client.get("/api/dashboard").json()["vehicles"]
    create_inspection(client)
    dashboard = client.get("/api/dashboard")
    assert dashboard.status_code == 200
    assert dashboard.json()["vehicles"] == before + 1
    assert dashboard.json()["estimates_are_demo_catalog"] is True


def test_report_generation_returns_a_real_pdf(client: TestClient) -> None:
    inspection_id = create_inspection(client)
    generated = client.post("/api/reports/generate", json={"inspection_id": inspection_id})
    assert generated.status_code == 201, generated.text
    downloaded = client.get(generated.json()["url"])
    assert downloaded.status_code == 200
    assert downloaded.content.startswith(b"%PDF")


def test_offline_inspection_summary_needs_no_vlm_provider(client: TestClient) -> None:
    inspection_id = create_inspection(client)
    result = client.post(f"/api/inspections/{inspection_id}/summary", json={"allow_external_transfer": False})
    assert result.status_code == 200
    assert result.json()["provider"] == "offline"


def test_external_image_summary_requires_manual_redaction_and_cleans_temporary_copy(client: TestClient) -> None:
    inspection_id = create_inspection(client)
    buffer = BytesIO()
    Image.new("RGB", (64, 64), color="white").save(buffer, format="PNG")
    analysis = client.post(
        "/api/analysis/image", data={"inspection_id": inspection_id},
        files={"file": ("photo.png", buffer.getvalue(), "image/png")},
    ).json()
    media_id = analysis["media_id"]
    # Supply a fixture annotation asset to exercise the transfer gate without running a model.
    annotated_name = f"test-{uuid4().hex}.jpg"
    ANNOTATED_DIR.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (64, 64), color="white").save(ANNOTATED_DIR / annotated_name, format="JPEG")
    database = SessionLocal()
    try:
        media = database.get(Media, media_id)
        assert media is not None
        media.analysis_status = "complete"
        media.annotated_name = annotated_name
        database.commit()
    finally:
        database.close()

    blocked = client.post(f"/api/inspections/{inspection_id}/summary", json={
        "allow_external_transfer": True, "media_id": media_id,
    })
    assert blocked.status_code == 422

    allowed = client.post(f"/api/inspections/{inspection_id}/summary", json={
        "allow_external_transfer": True,
        "media_id": media_id,
        "redaction_confirmed": True,
        "redaction_regions": [{"kind": "face", "x": 0.1, "y": 0.1, "width": 0.4, "height": 0.4}],
    })
    assert allowed.status_code == 200
    assert allowed.json()["provider"] == "offline"
    assert allowed.json()["redaction_applied"] is True
    anonymized_dir = Path(os.environ["AUTOINSPECT_STORAGE"]) / "anonymized"
    assert not list(anonymized_dir.glob("*.jpg"))


def test_external_image_summary_requires_completed_annotation(client: TestClient) -> None:
    inspection_id = create_inspection(client)
    buffer = BytesIO()
    Image.new("RGB", (32, 32), color="white").save(buffer, format="PNG")
    analysis = client.post(
        "/api/analysis/image", data={"inspection_id": inspection_id},
        files={"file": ("photo.png", buffer.getvalue(), "image/png")},
    ).json()
    response = client.post(f"/api/inspections/{inspection_id}/summary", json={
        "allow_external_transfer": True,
        "media_id": analysis["media_id"],
        "redaction_confirmed": True,
        "redaction_regions": [{"kind": "face", "x": 0.1, "y": 0.1, "width": 0.5, "height": 0.5}],
    })
    assert response.status_code == 409
    assert "image annotée" in response.json()["detail"]


def test_register_login_me_and_logout(client: TestClient) -> None:
    email = f"agent-{uuid4().hex}@autoinspect.test"
    registered = client.post("/api/auth/register", json={"full_name": "Agent Test", "email": email, "password": "Secret123!"})
    assert registered.status_code == 201, registered.text
    token = registered.json()["access_token"]

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == email

    logged_out = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert logged_out.status_code == 204

    revoked = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert revoked.status_code == 401

    logged_in = client.post("/api/auth/login", json={"email": email, "password": "Secret123!"})
    assert logged_in.status_code == 200


def test_login_lockout_after_failed_attempts(client: TestClient) -> None:
    email = f"locked-{uuid4().hex}@autoinspect.test"
    registered = client.post("/api/auth/register", json={"full_name": "Compte Verrouillé", "email": email, "password": "Secret123!"})
    assert registered.status_code == 201

    for _ in range(5):
        response = client.post("/api/auth/login", json={"email": email, "password": "WrongPassword1!"})
        assert response.status_code in {401, 423}

    locked = client.post("/api/auth/login", json={"email": email, "password": "Secret123!"})
    assert locked.status_code == 423


def test_change_password_revokes_all_sessions(client: TestClient) -> None:
    email = f"change-{uuid4().hex}@autoinspect.test"
    registered = client.post("/api/auth/register", json={"full_name": "Agent Changé", "email": email, "password": "Secret123!"})
    token = registered.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    changed = client.post("/api/auth/password", headers=headers, json={"current_password": "Secret123!", "new_password": "NouveauSecret123!"})
    assert changed.status_code == 200
    assert client.get("/api/auth/me", headers=headers).status_code == 401

    login = client.post("/api/auth/login", json={"email": email, "password": "NouveauSecret123!"})
    assert login.status_code == 200

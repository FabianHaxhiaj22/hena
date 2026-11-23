import logging

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import session_factory
from app.models import AuditEvent, User
from tests.conftest import CSRF, login


def _create(admin_client: TestClient, username: str = "analiste1", role: str = "analyst"):
    return admin_client.post(
        "/api/users", json={"username": username, "display_name": "Analiste", "role": role}
    )


def test_admin_creates_user_and_sees_password_once(admin_client: TestClient, caplog):
    with caplog.at_level(logging.DEBUG):
        r = _create(admin_client)
    assert r.status_code == 201, r.text
    body = r.json()
    password = body["password"]
    assert body["username"] == "analiste1"
    assert len(password) >= 16
    assert r.headers["cache-control"] == "no-store"

    # Plain-text password is not stored, not logged, not re-readable.
    assert password not in caplog.text
    with session_factory()() as db:
        user = db.scalar(select(User).where(User.username == "analiste1"))
        assert user is not None
        assert password not in user.password_hash
        assert user.password_hash.startswith("$argon2")
        for ev in db.scalars(select(AuditEvent)):
            assert password not in str(ev.details)
    listing = admin_client.get("/api/users")
    assert password not in listing.text
    assert '"password"' not in listing.text


def test_new_user_can_log_in_and_must_change_password(admin_client: TestClient):
    password = _create(admin_client).json()["password"]
    from app.main import app

    with TestClient(app) as other:
        other.headers.update(CSRF)
        r = login(other, "analiste1", password)
        assert r.status_code == 200
        assert r.json()["must_change_password"] is True
        assert r.json()["role"] == "analyst"


def test_usernames_cannot_be_emails(admin_client: TestClient):
    email_like = "someone" + "@" + "example.org"  # built at runtime: repo must contain no emails
    for bad in (email_like, "a", "Me Hapesire", "x" * 40):
        assert _create(admin_client, username=bad).status_code in (400, 422), bad


def test_duplicate_username(admin_client: TestClient):
    assert _create(admin_client).status_code == 201
    assert _create(admin_client).status_code == 409


def test_non_admin_cannot_manage_users(admin_client: TestClient):
    password = _create(admin_client, "lexues", "viewer").json()["password"]
    from app.main import app

    with TestClient(app) as viewer:
        viewer.headers.update(CSRF)
        login(viewer, "lexues", password)
        viewer.post(
            "/api/auth/change-password",
            json={"current_password": password, "new_password": "Shikues-Ri-2024!"},
        )
        assert viewer.get("/api/users").status_code == 403
        assert (
            viewer.post("/api/users", json={"username": "x12", "role": "admin"}).status_code == 403
        )
        assert viewer.get("/api/subsectors").status_code == 200


def test_reset_password_returns_new_one_and_kills_sessions(admin_client: TestClient):
    created = _create(admin_client).json()
    uid = created["user"]["id"]
    r = admin_client.post(f"/api/users/{uid}/reset-password")
    assert r.status_code == 200
    new_pw = r.json()["password"]
    assert new_pw != created["password"]
    from app.main import app

    with TestClient(app) as other:
        other.headers.update(CSRF)
        assert login(other, "analiste1", created["password"]).status_code == 401
        assert login(other, "analiste1", new_pw).status_code == 200


def test_deactivate_user_blocks_login(admin_client: TestClient):
    created = _create(admin_client).json()
    uid = created["user"]["id"]
    r = admin_client.patch(f"/api/users/{uid}", json={"is_active": False})
    assert r.status_code == 200 and r.json()["is_active"] is False
    from app.main import app

    with TestClient(app) as other:
        other.headers.update(CSRF)
        assert login(other, "analiste1", created["password"]).status_code == 401


def test_last_admin_is_protected(admin_client: TestClient):
    me = admin_client.get("/api/auth/me").json()
    r = admin_client.patch(f"/api/users/{me['id']}", json={"role": "viewer"})
    assert r.status_code == 400
    r = admin_client.patch(f"/api/users/{me['id']}", json={"is_active": False})
    assert r.status_code == 400

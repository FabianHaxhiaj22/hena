import logging

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import session_factory
from app.models import Subsector, User
from app.security import decode_session_token
from tests.conftest import ADMIN_PASSWORD, login


def test_health_is_public(client: TestClient):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_everything_else_requires_login(client: TestClient):
    for path in ("/api/auth/me", "/api/users", "/api/subsectors", "/api/stats/overview"):
        assert client.get(path).status_code == 401, path


def test_first_admin_is_bootstrapped_and_must_change_password(client: TestClient):
    r = login(client, "admin", ADMIN_PASSWORD)
    assert r.status_code == 200
    assert r.json()["role"] == "admin"
    assert r.json()["must_change_password"] is True
    # Until the password is changed, the rest of the app is blocked.
    assert client.get("/api/users").status_code == 403
    assert client.get("/api/subsectors").status_code == 403


def test_session_cookie_is_httponly_and_strict(client: TestClient):
    r = login(client, "admin", ADMIN_PASSWORD)
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=strict" in cookie


def test_wrong_password_and_lockout(client: TestClient):
    for _ in range(5):
        assert login(client, "admin", "gabim-gabim-gabim").status_code == 401
    # Locked even with the right password now.
    assert login(client, "admin", ADMIN_PASSWORD).status_code == 429


def test_unknown_user_same_error(client: TestClient):
    r = login(client, "nuk-ekziston", "cfaredo-qe-te-jete")
    assert r.status_code == 401
    assert "gabuar" in r.json()["detail"]


def test_csrf_header_required_on_mutations(client: TestClient):
    client.headers.pop("X-Hena-Request")
    r = login(client, "admin", ADMIN_PASSWORD)
    assert r.status_code == 403


def test_change_password_rules(client: TestClient):
    login(client, "admin", ADMIN_PASSWORD)
    bad = [
        ("gabim", "Nje-Fjalekalim-I-Mire-1"),  # wrong current password
        (ADMIN_PASSWORD, "shkurt"),  # too short
        (ADMIN_PASSWORD, "admin-admin-admin-1"),  # contains username
        (ADMIN_PASSWORD, ADMIN_PASSWORD),  # unchanged
    ]
    for current, new in bad:
        r = client.post(
            "/api/auth/change-password", json={"current_password": current, "new_password": new}
        )
        assert r.status_code == 400, (current, new)


def test_change_password_invalidates_old_sessions(client: TestClient):
    login(client, "admin", ADMIN_PASSWORD)
    old_cookie = client.cookies.get("hena_session")
    r = client.post(
        "/api/auth/change-password",
        json={"current_password": ADMIN_PASSWORD, "new_password": "Nje-Fjalekalim-I-Mire-1"},
    )
    assert r.status_code == 200
    assert r.json()["must_change_password"] is False
    assert client.get("/api/subsectors").status_code == 200  # new cookie works

    assert client.get("/api/auth/me").status_code == 200  # the new session is valid
    # Replace the cookie (same domain) rather than adding a second one: with two cookies of
    # the same name, which one the test client sends depends on cookie-jar internals.
    domain = next(c.domain for c in client.cookies.jar if c.name == "hena_session")
    client.cookies.clear()
    client.cookies.set("hena_session", old_cookie, domain=domain)
    assert client.get("/api/auth/me").status_code == 401


def test_logout_clears_cookie(admin_client: TestClient):
    admin_client.post("/api/auth/logout")
    assert admin_client.get("/api/auth/me").status_code == 401


def test_tampered_token_rejected():
    assert decode_session_token("not-a-token") is None


def test_subsectors_seeded(admin_client: TestClient):
    names = [s["name"] for s in admin_client.get("/api/subsectors").json()]
    assert names[0] == "Imazheria"
    assert "Ilaçet e përgjithshme" in names
    assert len(names) == 9
    with session_factory()() as db:
        assert db.scalar(select(Subsector).where(Subsector.code == "tjeter")) is not None


def test_bootstrap_password_never_logged(caplog):
    from app.bootstrap import ensure_first_admin

    with session_factory()() as db:
        db.query(User).delete()
        db.commit()
        with caplog.at_level(logging.DEBUG):
            assert ensure_first_admin(db) is True
    assert ADMIN_PASSWORD not in caplog.text


def test_walkthrough_is_remembered_per_user(admin_client: TestClient):
    me = admin_client.get("/api/auth/me").json()
    assert me["tour_seen_at"] is None  # first login: the app shows the walkthrough
    r = admin_client.post("/api/auth/tour-seen")
    assert r.status_code == 200
    seen = r.json()["tour_seen_at"]
    assert seen is not None
    # Idempotent: a second call keeps the first time, and /me reports it. (SQLite reads
    # the time back without its zone, so compare without the "Z".)
    same = seen.removesuffix("Z")
    assert admin_client.post("/api/auth/tour-seen").json()["tour_seen_at"].removesuffix("Z") == same
    assert admin_client.get("/api/auth/me").json()["tour_seen_at"].removesuffix("Z") == same
    # Another user still gets the walkthrough.
    with session_factory()() as db:
        others = db.scalars(select(User).where(User.username != "admin")).all()
        assert all(u.tour_seen_at is None for u in others)


def test_walkthrough_flag_needs_login(client: TestClient):
    assert client.post("/api/auth/tour-seen").status_code == 401

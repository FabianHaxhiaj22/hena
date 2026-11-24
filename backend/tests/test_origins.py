"""CORS and Origin checks: localhost, the LAN (from HENA_CORS_NETWORKS) and Tailscale only."""

import pytest
from fastapi.testclient import TestClient

from app.origins import is_allowed_origin
from tests.conftest import ADMIN_PASSWORD


@pytest.mark.parametrize(
    "origin",
    [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://[::1]:5173",
        "http://192.168.1.20:5173",  # LAN configured in conftest
        "http://100.64.0.1:5173",  # Tailscale CGNAT range
        "http://100.127.255.254:5173",
        "https://hena-pc.tail1234.ts.net",  # MagicDNS suffix configured in conftest
    ],
)
def test_allowed(origin: str):
    assert is_allowed_origin(origin)


@pytest.mark.parametrize(
    "origin",
    [
        None,
        "",
        "null",
        "http://8.8.8.8:5173",
        "http://192.168.2.20:5173",  # a different LAN
        "http://10.0.0.5:5173",
        "http://100.128.0.1:5173",  # just outside 100.64.0.0/10
        "http://100.63.255.255:5173",
        "https://evil.example",
        "https://localhost.evil.example",
        "https://other.ts.net",  # another tailnet
        "ftp://127.0.0.1",
        "http://user@127.0.0.1",
        "http://127.0.0.1/path",
    ],
)
def test_rejected(origin: str | None):
    assert not is_allowed_origin(origin)


def test_preflight_from_tailscale_gets_cors_headers(client: TestClient):
    r = client.options(
        "/api/auth/login",
        headers={
            "Origin": "http://100.101.102.103:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-hena-request",
        },
    )
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "http://100.101.102.103:5173"
    assert r.headers["access-control-allow-credentials"] == "true"


def test_preflight_from_public_origin_refused(client: TestClient):
    r = client.options(
        "/api/auth/login",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert "access-control-allow-origin" not in r.headers


def test_simple_request_headers(client: TestClient):
    ok = client.get("/api/health", headers={"Origin": "http://192.168.1.20:5173"})
    assert ok.headers["access-control-allow-origin"] == "http://192.168.1.20:5173"
    bad = client.get("/api/health", headers={"Origin": "http://8.8.8.8"})
    assert "access-control-allow-origin" not in bad.headers


def test_mutation_from_disallowed_origin_is_rejected_server_side(client: TestClient):
    body = {"username": "admin", "password": ADMIN_PASSWORD}
    bad = client.post("/api/auth/login", json=body, headers={"Origin": "https://evil.example"})
    assert bad.status_code == 403
    ok = client.post("/api/auth/login", json=body, headers={"Origin": "http://100.64.5.6:5173"})
    assert ok.status_code == 200
    # Same-origin requests through the dev proxy from a LAN address work too.
    client.cookies.clear()
    lan = client.post("/api/auth/login", json=body, headers={"Origin": "http://192.168.1.11:5173"})
    assert lan.status_code == 200

"""Prometheus instrumentation (app/observability.py) and the readiness endpoint."""

import urllib.request

from prometheus_client import REGISTRY, generate_latest

from app.observability import UNMATCHED, start_metrics_server


def sample(name: str, **labels: str) -> float:
    return REGISTRY.get_sample_value(name, labels) or 0.0


def test_requests_are_counted_by_route_template_and_status(admin_client):
    before_ok = sample(
        "hena_http_requests_total", method="GET", handler="/api/auth/me", status="200"
    )
    before_404 = sample(
        "hena_http_requests_total",
        method="GET",
        handler="/api/tenders/{tender_id}",
        status="404",
    )
    assert admin_client.get("/api/auth/me").status_code == 200
    assert admin_client.get("/api/tenders/987654321").status_code == 404

    assert (
        sample("hena_http_requests_total", method="GET", handler="/api/auth/me", status="200")
        == before_ok + 1
    )
    # The raw id never becomes a label value: one series per route, not per tender.
    assert (
        sample(
            "hena_http_requests_total",
            method="GET",
            handler="/api/tenders/{tender_id}",
            status="404",
        )
        == before_404 + 1
    )
    assert b"/api/tenders/987654321" not in generate_latest()


def test_latency_histogram_and_in_progress_gauge(client):
    count = "hena_http_request_duration_seconds_count"
    before = sample(count, method="GET", handler="/api/health")
    client.get("/api/health")
    assert sample(count, method="GET", handler="/api/health") == before + 1
    # +Inf bucket equals the count; nothing is left "in progress" afterwards.
    assert sample(
        "hena_http_request_duration_seconds_bucket", method="GET", handler="/api/health", le="+Inf"
    ) == sample(count, method="GET", handler="/api/health")
    assert sample("hena_http_requests_in_progress", method="GET") == 0


def test_unknown_paths_collapse_into_one_label(client):
    before = sample("hena_http_requests_total", method="GET", handler=UNMATCHED, status="404")
    for path in ("/api/nope", "/wp-login.php", "/x/y/z"):
        client.get(path)
    assert (
        sample("hena_http_requests_total", method="GET", handler=UNMATCHED, status="404")
        == before + 3
    )
    assert b"wp-login" not in generate_latest()


def test_unknown_methods_collapse_into_other(client):
    client.request("PROPFIND", "/api/health")
    body = generate_latest()
    assert b'method="PROPFIND"' not in body
    assert b'method="OTHER",status="405"' in body


def test_unhandled_exceptions_count_as_500():
    from fastapi.testclient import TestClient

    from app.main import create_app

    app = create_app()

    @app.get("/api/test-boom")
    def boom_route():
        raise RuntimeError("simulated failure")

    labels = {"method": "GET", "handler": "/api/test-boom"}
    with TestClient(app, raise_server_exceptions=False) as c:
        assert c.get("/api/test-boom").status_code == 500
    assert sample("hena_http_requests_total", **labels, status="500") == 1
    assert sample("hena_http_exceptions_total", **labels, exception_type="RuntimeError") == 1


def test_readiness_answers_503_when_the_database_fails(client, monkeypatch):
    from app.routers import meta

    def boom(*_a, **_k):
        raise RuntimeError("simulated failure")

    monkeypatch.setattr(meta, "text", boom)  # /api/health/ready builds its query with text()
    before = sample(
        "hena_http_requests_total", method="GET", handler="/api/health/ready", status="503"
    )
    # The readiness handler catches DB errors itself and answers 503, not 500.
    assert client.get("/api/health/ready").status_code == 503
    assert (
        sample("hena_http_requests_total", method="GET", handler="/api/health/ready", status="503")
        == before + 1
    )


def test_auth_errors_are_counted_as_4xx(client):
    before = sample("hena_http_requests_total", method="GET", handler="/api/auth/me", status="401")
    client.cookies.clear()
    assert client.get("/api/auth/me").status_code == 401
    assert (
        sample("hena_http_requests_total", method="GET", handler="/api/auth/me", status="401")
        == before + 1
    )


def test_metrics_are_not_served_by_the_public_app(client):
    # The frontend proxies /api/* to this app; neither path may expose metrics.
    for path in ("/metrics", "/api/metrics"):
        r = client.get(path)
        assert r.status_code == 404
        assert "hena_http_requests_total" not in r.text


def test_metrics_server_serves_the_registry_on_its_own_port(client):
    client.get("/api/health")
    server = start_metrics_server(0, "127.0.0.1")  # port 0 = any free port
    try:
        port = server.server_address[1]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/metrics", timeout=5) as r:  # noqa: S310
            body = r.read().decode()
    finally:
        server.shutdown()
    assert "hena_http_requests_total" in body
    assert "hena_http_request_duration_seconds_bucket" in body


def test_readiness_checks_the_database(client):
    r = client.get("/api/health/ready")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "up"}

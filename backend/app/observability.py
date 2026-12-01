"""Prometheus metrics for the API (RED method: Rate, Errors, Duration, plus in-flight).

The metrics are NOT served by the API app. They live on a second, tiny HTTP server
(HENA_METRICS_PORT, 9464 in docker-compose) that is never published to the host, so
only containers on the Docker network (Prometheus) can scrape them. The public path
(frontend :5173 -> /api/* -> backend :8000) has no /metrics route at all.

Labels are kept low-cardinality on purpose: `handler` is the route *template*
(`/api/tenders/{tender_id:int}`), never the raw path, and unknown paths collapse into
one `unmatched` value, so a scanner hitting random URLs cannot blow up the series count.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Iterable
from typing import Any

from prometheus_client import REGISTRY, Counter, Gauge, Histogram, start_http_server
from prometheus_client.core import GaugeMetricFamily
from prometheus_client.registry import Collector
from sqlalchemy.pool import QueuePool
from starlette.types import ASGIApp, Message, Receive, Scope, Send

log = logging.getLogger("hena.metrics")

UNMATCHED = "unmatched"
KNOWN_METHODS = frozenset({"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"})

# Latency buckets (seconds). Dense around 50 ms - 1 s, where this API lives, so
# histogram_quantile() can tell p95 = 120 ms from p95 = 400 ms.
LATENCY_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 0.75, 1.0, 2.5, 5.0, 10.0)

REQUESTS = Counter(
    "hena_http_requests_total",
    "HTTP requests handled by the API, by route template and status code.",
    ["method", "handler", "status"],
)
LATENCY = Histogram(
    "hena_http_request_duration_seconds",
    "Time from receiving the request to sending the last response byte.",
    ["method", "handler"],
    buckets=LATENCY_BUCKETS,
)
# By method only: the route is known only once the router has matched the request,
# and a request that is still in flight has not finished going through the router.
IN_PROGRESS = Gauge(
    "hena_http_requests_in_progress",
    "Requests currently being handled.",
    ["method"],
)
EXCEPTIONS = Counter(
    "hena_http_exceptions_total",
    "Unhandled exceptions raised by a handler (each one becomes a 500).",
    ["method", "handler", "exception_type"],
)


def route_template(scope: Scope) -> str:
    """Template of the route that handled the request (`/api/tenders/{tender_id}`).

    The router stores the matched route in the scope; read it *after* the app ran.
    Paths that match no route (404, or rejected by a middleware first) become `unmatched`.
    """
    route = scope.get("route")
    return getattr(route, "path_format", None) or getattr(route, "path", None) or UNMATCHED


class MetricsMiddleware:
    """Pure ASGI middleware, so streaming responses (CSV export) are timed to the end."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = scope["method"] if scope["method"] in KNOWN_METHODS else "OTHER"
        status = 500  # if the app dies before sending headers, the client sees a 500

        async def send_and_record(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        in_progress = IN_PROGRESS.labels(method=method)
        in_progress.inc()
        start = time.perf_counter()
        try:
            await self.app(scope, receive, send_and_record)
        except Exception as exc:
            status = 500
            EXCEPTIONS.labels(
                method=method, handler=route_template(scope), exception_type=type(exc).__name__
            ).inc()
            raise
        finally:
            handler = route_template(scope)
            LATENCY.labels(method=method, handler=handler).observe(time.perf_counter() - start)
            REQUESTS.labels(method=method, handler=handler, status=str(status)).inc()
            in_progress.dec()


class DbPoolCollector(Collector):
    """Connection-pool saturation of the app's SQLAlchemy engine (read at scrape time)."""

    def collect(self) -> Iterable[GaugeMetricFamily]:
        from app import db  # late import: the engine is created lazily

        engine = db._engine
        pool = engine.pool if engine is not None else None
        if not isinstance(pool, QueuePool):
            return
        conns = GaugeMetricFamily(
            "hena_db_pool_connections",
            "Connections in the API's SQLAlchemy pool, by state.",
            labels=["state"],
        )
        conns.add_metric(["checked_out"], pool.checkedout())
        conns.add_metric(["idle"], pool.checkedin())
        yield conns
        limit = GaugeMetricFamily(
            "hena_db_pool_max_connections",
            "Most connections the pool will open (pool_size + max_overflow).",
        )
        limit.add_metric([], pool.size() + pool._max_overflow)
        yield limit


_pool_collector: DbPoolCollector | None = None


def register_pool_collector() -> None:
    global _pool_collector
    if _pool_collector is None:
        _pool_collector = DbPoolCollector()
        REGISTRY.register(_pool_collector)


def start_metrics_server(port: int, addr: str) -> Any:
    """Serve the default registry on addr:port in a daemon thread. Returns the server."""
    register_pool_collector()
    server, _thread = start_http_server(port, addr=addr)
    log.info("Prometheus metrics on %s:%s (internal network only)", addr, port)
    return server

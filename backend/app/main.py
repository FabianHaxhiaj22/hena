import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.bootstrap import ensure_first_admin
from app.db import session_factory
from app.origins import NetworkCORSMiddleware, is_allowed_origin
from app.routers import auth, classifier, explore, meta, network, tenders, users

log = logging.getLogger("hena")

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
CSRF_HEADER = "x-hena-request"


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        with session_factory()() as db:
            ensure_first_admin(db)
    except Exception:  # noqa: BLE001 - keep serving /api/health even if DB is not ready
        log.exception("Admin bootstrap failed")
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="Hëna API", version="0.1.0", lifespan=lifespan)

    # CORS only for localhost, the configured LAN and Tailscale (app/origins.py).
    app.add_middleware(
        NetworkCORSMiddleware,
        allow_origins=[],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-Hena-Request"],
    )

    @app.middleware("http")
    async def csrf_guard(request: Request, call_next):
        # Session cookie is SameSite=Strict; additionally require a custom header on
        # state-changing requests (cross-site HTML forms cannot send it), and refuse
        # them outright when the browser's Origin is outside the allowed networks.
        if request.method not in SAFE_METHODS and request.url.path.startswith("/api/"):
            origin = request.headers.get("origin")
            if request.headers.get(CSRF_HEADER) != "1" or (
                origin is not None and not is_allowed_origin(origin)
            ):
                return JSONResponse({"detail": "Kërkesë e pavlefshme."}, status_code=403)
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("X-Frame-Options", "DENY")
        return response

    app.include_router(meta.router)
    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(network.router)
    app.include_router(classifier.router)
    app.include_router(tenders.router)
    app.include_router(explore.router)
    return app


app = create_app()

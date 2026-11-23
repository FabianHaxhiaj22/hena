import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.bootstrap import ensure_first_admin
from app.config import get_settings
from app.db import session_factory
from app.routers import auth, meta, users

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

    origins = [o.strip() for o in get_settings().cors_origins.split(",") if o.strip()]
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.middleware("http")
    async def csrf_guard(request: Request, call_next):
        # Session cookie is SameSite=Strict; additionally require a custom header on
        # state-changing requests, which cross-site HTML forms cannot send.
        if (
            request.method not in SAFE_METHODS
            and request.url.path.startswith("/api/")
            and request.headers.get(CSRF_HEADER) != "1"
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
    return app


app = create_app()

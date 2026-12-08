import os
import secrets
import tempfile
from pathlib import Path

import pytest

# Configure the environment BEFORE the app is imported.
_tmpdir = tempfile.mkdtemp(prefix="hena-test-")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{Path(_tmpdir) / 'test.db'}")
os.environ["HENA_SECRET_KEY"] = secrets.token_urlsafe(48)
os.environ["HENA_ADMIN_USERNAME"] = "admin"
os.environ["HENA_ADMIN_PASSWORD"] = "Fillestar-Test-2024!"
os.environ["HENA_CORS_NETWORKS"] = "127.0.0.0/8,::1/128,192.168.1.0/24,100.64.0.0/10"
os.environ["HENA_CORS_HOSTS"] = "localhost,.tail1234.ts.net"

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import delete  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db import reset_engine, session_factory  # noqa: E402
from app.models import AuditEvent, TenderLabel, User  # noqa: E402
from app.security import client_throttle, login_throttle  # noqa: E402

ADMIN_PASSWORD = os.environ["HENA_ADMIN_PASSWORD"]
CSRF = {"X-Hena-Request": "1"}


@pytest.fixture(scope="session", autouse=True)
def _migrated_db():
    get_settings.cache_clear()
    reset_engine()
    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "alembic"))
    command.upgrade(cfg, "head")
    yield
    reset_engine()


@pytest.fixture(autouse=True)
def _clean_users():
    with session_factory()() as db:
        db.execute(delete(TenderLabel))
        db.execute(delete(AuditEvent))
        db.execute(delete(User))
        db.commit()
    login_throttle.reset()
    client_throttle.reset()
    yield


@pytest.fixture
def client():
    from app.main import app

    with TestClient(app) as c:  # lifespan runs -> first admin bootstrapped
        c.headers.update(CSRF)
        yield c


def login(client: TestClient, username: str, password: str):
    return client.post("/api/auth/login", json={"username": username, "password": password})


@pytest.fixture
def admin_client(client: TestClient) -> TestClient:
    """Logged-in admin who already replaced the bootstrap password."""
    assert login(client, "admin", ADMIN_PASSWORD).status_code == 200
    r = client.post(
        "/api/auth/change-password",
        json={"current_password": ADMIN_PASSWORD, "new_password": "Shefi-I-Ri-2024!"},
    )
    assert r.status_code == 200, r.text
    return client

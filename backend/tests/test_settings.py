"""The backend refuses to start without a database URL and a real secret key."""

import pytest

from app.config import SettingsError, get_settings


@pytest.fixture
def fresh_settings():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_missing_database_url_is_refused(monkeypatch, fresh_settings):
    monkeypatch.delenv("DATABASE_URL")
    with pytest.raises(SettingsError, match="DATABASE_URL"):
        get_settings()


def test_missing_secret_key_is_refused(monkeypatch, fresh_settings):
    monkeypatch.delenv("HENA_SECRET_KEY")
    with pytest.raises(SettingsError, match="HENA_SECRET_KEY"):
        get_settings()


@pytest.mark.parametrize(
    "key",
    [
        "too-short-key",
        "change-me-to-a-long-random-string-of-at-least-32-chars",  # .env.example
        "a" * 64,
        "abababababababababababababababababab",
    ],
)
def test_weak_secret_key_is_refused_without_echoing_it(monkeypatch, fresh_settings, key):
    monkeypatch.setenv("HENA_SECRET_KEY", key)
    with pytest.raises(SettingsError, match="HENA_SECRET_KEY") as e:
        get_settings()
    assert key not in str(e.value)
    assert e.value.__cause__ is None and e.value.__suppress_context__


def test_example_database_password_is_refused(monkeypatch, fresh_settings):
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://hena:change-me-db-password@db:5432/hena",  # scan:allow (example)
    )
    with pytest.raises(SettingsError, match="DATABASE_URL") as e:
        get_settings()
    assert "change-me-db-password" not in str(e.value)


def test_app_is_not_created_without_settings(monkeypatch, fresh_settings):
    from app.main import create_app

    monkeypatch.delenv("HENA_SECRET_KEY")
    with pytest.raises(SettingsError):
        create_app()


def test_alembic_refuses_without_database_url(monkeypatch):
    from pathlib import Path

    from alembic import command
    from alembic.config import Config

    backend = Path(__file__).resolve().parents[1]
    cfg = Config()  # no ini file: leave the test run's logging alone
    cfg.set_main_option("script_location", str(backend / "alembic"))
    monkeypatch.delenv("DATABASE_URL")
    with pytest.raises(SystemExit, match="DATABASE_URL"):
        command.current(cfg)

"""Application settings, read from environment variables (see /.env.example).

Secrets are never hard-coded here: SECRET_KEY has no default and the first
admin account is only created when HENA_ADMIN_USERNAME / HENA_ADMIN_PASSWORD
are provided at runtime.
"""

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    database_url: str = Field(
        default="postgresql+psycopg://hena:hena@localhost:5432/hena",
        alias="DATABASE_URL",
    )
    secret_key: SecretStr = Field(alias="HENA_SECRET_KEY", min_length=32)

    # Session cookie
    session_cookie_name: str = "hena_session"
    session_hours: int = Field(default=12, alias="HENA_SESSION_HOURS")
    cookie_secure: bool = Field(default=False, alias="HENA_COOKIE_SECURE")

    # First admin (bootstrap only; ignored once any user exists)
    admin_username: str | None = Field(default=None, alias="HENA_ADMIN_USERNAME")
    admin_password: SecretStr | None = Field(default=None, alias="HENA_ADMIN_PASSWORD")

    # Login throttling
    login_max_failures: int = 5
    login_lockout_seconds: int = 300

    # Browser origins allowed for CORS and for state-changing requests (see app/origins.py).
    # Default: loopback + Tailscale (100.64.0.0/10). Add the LAN subnet in .env.
    cors_networks: str = Field(
        default="127.0.0.0/8,::1/128,100.64.0.0/10", alias="HENA_CORS_NETWORKS"
    )
    cors_hosts: str = Field(default="localhost", alias="HENA_CORS_HOSTS")


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]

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

    # Subsector classifier: the labelled title corpus (synthetic, public seed).
    title_corpus_path: str = Field(
        default="/data/synthetic/title_corpus.json", alias="HENA_TITLE_CORPUS"
    )

    # LLM (document analysis, "Ma shpjego"). Without an API key everything uses the
    # rule-based / template fallbacks. Provider: "gemini" (default; key from GEMINI_API_KEY
    # or HENA_LLM_API_KEY), "anthropic", or "none" to force the fallbacks. The key is
    # never logged or returned by the API.
    llm_provider: str = Field(default="", alias="HENA_LLM_PROVIDER")
    llm_api_key: SecretStr | None = Field(default=None, alias="HENA_LLM_API_KEY")
    llm_model: str = Field(default="", alias="HENA_LLM_MODEL")
    gemini_api_key: SecretStr | None = Field(default=None, alias="GEMINI_API_KEY")

    # Prometheus metrics (app/observability.py). Served on their own port, which
    # docker-compose never publishes, so only Prometheus on the Docker network can scrape
    # them. Unset = no metrics server (tests, local runs without Docker).
    metrics_port: int | None = Field(default=None, alias="HENA_METRICS_PORT")
    metrics_addr: str = Field(default="0.0.0.0", alias="HENA_METRICS_ADDR")  # noqa: S104


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]

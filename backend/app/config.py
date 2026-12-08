"""Application settings, read from environment variables (see /.env.example).

Secrets are never hard-coded here. DATABASE_URL and HENA_SECRET_KEY have no default:
without them the backend refuses to start (the app validates its settings at startup),
and so does a value still holding a ``change-me`` placeholder from .env.example. The
first admin account is only created when HENA_ADMIN_USERNAME / HENA_ADMIN_PASSWORD are
provided at runtime.
"""

from functools import lru_cache

from pydantic import Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Every placeholder secret in .env.example contains this marker.
PLACEHOLDER_MARKER = "change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    database_url: str = Field(alias="DATABASE_URL", min_length=1)
    secret_key: SecretStr = Field(alias="HENA_SECRET_KEY", min_length=32)

    @field_validator("database_url")
    @classmethod
    def _no_placeholder_db_password(cls, v: str) -> str:
        if PLACEHOLDER_MARKER in v.lower():
            raise ValueError("DATABASE_URL still has the example password; set POSTGRES_PASSWORD")
        return v

    @field_validator("secret_key")
    @classmethod
    def _strong_secret_key(cls, v: SecretStr) -> SecretStr:
        key = v.get_secret_value()
        if PLACEHOLDER_MARKER in key.lower():
            raise ValueError("HENA_SECRET_KEY is the example placeholder; generate a random one")
        if len(set(key)) < 10:
            raise ValueError("HENA_SECRET_KEY is too repetitive; generate a random one")
        return v

    # Session cookie
    session_cookie_name: str = "hena_session"
    session_hours: int = Field(default=12, alias="HENA_SESSION_HOURS")
    cookie_secure: bool = Field(default=False, alias="HENA_COOKIE_SECURE")

    # First admin (bootstrap only; ignored once any user exists)
    admin_username: str | None = Field(default=None, alias="HENA_ADMIN_USERNAME")
    admin_password: SecretStr | None = Field(default=None, alias="HENA_ADMIN_PASSWORD")

    # Login throttling: failures per username, and per client address (against trying
    # one password on many usernames), both counted over the same window.
    login_max_failures: int = 5
    login_max_failures_per_client: int = 20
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


class SettingsError(RuntimeError):
    """The environment is missing a required setting or holds an unsafe one."""


@lru_cache
def get_settings() -> Settings:
    try:
        return Settings()  # type: ignore[call-arg]
    except ValidationError as e:
        # Name the settings and the problems, never the values: a rejected secret must
        # not end up in a log.
        problems = "; ".join(
            f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}"
            for err in e.errors(include_input=False, include_url=False)
        )
        raise SettingsError(f"Invalid settings, refusing to start: {problems}") from None

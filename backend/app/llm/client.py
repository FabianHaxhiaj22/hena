"""The provider behind the LLM features, chosen by HENA_LLM_PROVIDER.

    HENA_LLM_PROVIDER   "" / "gemini" (default) | "anthropic" | "none" (fallbacks only)
    GEMINI_API_KEY      Gemini API key (used when HENA_LLM_API_KEY is empty)
    HENA_LLM_API_KEY    the provider's API key (overrides GEMINI_API_KEY)
    HENA_LLM_MODEL      optional; default gemini-3.1-flash-lite / claude-opus-5-5

No key at all = rule-based / template fallbacks only.

Every call asks for JSON that must match a schema (structured outputs), so the answer
can be parsed and checked; free-form text is never trusted directly. A refusal, a
truncated answer, invalid JSON or an API error raise LLMError, and the caller falls back
to its rule-based / template path and records why.

Adding a provider means one more class with ``complete_json`` and one entry in
``PROVIDERS``.
"""

import json
import threading
from dataclasses import dataclass
from typing import Protocol

from app.config import get_settings


class LLMError(Exception):
    """An LLM call that produced no usable answer. The message never contains the key."""


class LLMClient(Protocol):
    provider: str
    model: str

    def complete_json(self, system: str, user: str, schema: dict, max_tokens: int = 4096) -> dict:
        """Answer as JSON matching ``schema``, or raise LLMError."""
        ...


class AnthropicClient:
    """Claude through the official Anthropic SDK (Messages API, structured outputs)."""

    provider = "anthropic"
    # Server-side fallback: if the model declines (refusal), the API retries the same
    # request on a fallback model it chooses, inside the same call.
    FALLBACK_BETA = "server-side-fallback-2026-07-01"
    EFFORT = "medium"

    def __init__(self, api_key: str, model: str):
        import anthropic  # imported lazily: the app runs without it when no key is set

        self._anthropic = anthropic
        self._client = anthropic.Anthropic(api_key=api_key, max_retries=2, timeout=120.0)
        self.model = model

    def complete_json(self, system: str, user: str, schema: dict, max_tokens: int = 4096) -> dict:
        a = self._anthropic
        try:
            resp = self._client.beta.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                betas=[self.FALLBACK_BETA],
                fallbacks="default",
                output_config={
                    "effort": self.EFFORT,
                    "format": {"type": "json_schema", "schema": schema},
                },
                system=system,
                messages=[{"role": "user", "content": user}],
            )
        except a.RateLimitError as e:
            raise LLMError("rate limited by the provider") from e
        except a.AuthenticationError as e:
            raise LLMError("the API key was rejected") from e
        except a.APIStatusError as e:
            raise LLMError(f"provider error {e.status_code}") from e
        except a.APIConnectionError as e:
            raise LLMError("could not reach the provider") from e
        if resp.stop_reason == "refusal":
            raise LLMError("the model declined the request")
        if resp.stop_reason == "max_tokens":
            raise LLMError("the answer was cut off (max_tokens)")
        text = next((b.text for b in resp.content if b.type == "text"), None)
        if not text:
            raise LLMError("empty answer")
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            raise LLMError("the answer was not valid JSON") from e
        if not isinstance(data, dict):
            raise LLMError("the answer was not a JSON object")
        return data


class GeminiClient:
    """Google Gemini through the official google-genai SDK (JSON output with a schema)."""

    provider = "gemini"
    TIMEOUT_MS = 90_000

    def __init__(self, api_key: str, model: str):
        from google import genai  # imported lazily, like the Anthropic SDK
        from google.genai import errors, types

        self._types, self._errors = types, errors
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=self.TIMEOUT_MS,
                retry_options=types.HttpRetryOptions(attempts=3, http_status_codes=[429, 503]),
            ),
        )
        self.model = model

    def complete_json(self, system: str, user: str, schema: dict, max_tokens: int = 4096) -> dict:
        t, errors = self._types, self._errors
        try:
            resp = self._client.models.generate_content(
                model=self.model,
                contents=user,
                config=t.GenerateContentConfig(
                    system_instruction=system,
                    response_mime_type="application/json",
                    response_json_schema=schema,
                    max_output_tokens=max_tokens,
                ),
            )
        except errors.APIError as e:
            code = getattr(e, "code", None)
            if code == 429:
                raise LLMError("rate limited by the provider") from e
            if code in (401, 403):
                raise LLMError("the API key was rejected") from e
            raise LLMError(f"provider error {code}") from e
        except Exception as e:  # network errors from the HTTP layer
            raise LLMError(f"could not reach the provider ({type(e).__name__})") from e
        cand = resp.candidates[0] if resp.candidates else None
        reason = getattr(getattr(cand, "finish_reason", None), "name", None)
        if cand is None or reason in {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII"}:
            raise LLMError("the model declined the request")
        if reason == "MAX_TOKENS":
            raise LLMError("the answer was cut off (max_tokens)")
        text = resp.text
        if not text:
            raise LLMError("empty answer")
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            raise LLMError("the answer was not valid JSON") from e
        if not isinstance(data, dict):
            raise LLMError("the answer was not a JSON object")
        return data


PROVIDERS = {"gemini": GeminiClient, "anthropic": AnthropicClient}
DEFAULT_MODELS = {"gemini": "gemini-3.1-flash-lite", "anthropic": "claude-opus-5-5"}


@dataclass(frozen=True)
class LLMStatus:
    mode: str  # "llm" or "rules"
    provider: str | None
    model: str | None
    reason: str | None  # why the fallback is used

    def as_dict(self) -> dict:
        return {
            "mode": self.mode,
            "provider": self.provider,
            "model": self.model,
            "reason": self.reason,
        }


def _key_and_provider() -> tuple[str, str]:
    """The API key and provider. HENA_LLM_API_KEY wins; else GEMINI_API_KEY means Gemini."""
    s = get_settings()
    provider = (s.llm_provider or "").strip().lower()
    key = s.llm_api_key.get_secret_value().strip() if s.llm_api_key else ""
    gemini = s.gemini_api_key.get_secret_value().strip() if s.gemini_api_key else ""
    if not key and gemini and provider in {"", "gemini"}:
        return gemini, "gemini"
    return key, provider or "gemini"


def llm_status() -> LLMStatus:
    s = get_settings()
    if (s.llm_provider or "").strip().lower() in {"none", "off", "rules"}:
        return LLMStatus("rules", None, None, "HENA_LLM_PROVIDER=none")
    key, provider = _key_and_provider()
    if not key:
        return LLMStatus("rules", None, None, "no API key (GEMINI_API_KEY / HENA_LLM_API_KEY)")
    if provider not in PROVIDERS:
        return LLMStatus("rules", None, None, f"unknown provider '{provider}'")
    model = (s.llm_model or "").strip() or DEFAULT_MODELS[provider]
    return LLMStatus("llm", provider, model, None)


_lock = threading.Lock()
_cached: dict[tuple, LLMClient] = {}
_override: list[LLMClient | None] = []


def get_client() -> LLMClient | None:
    """The configured client, or None when the fallbacks must be used."""
    if _override:
        return _override[-1]
    status = llm_status()
    if status.mode != "llm":
        return None
    key, _ = _key_and_provider()
    cache_key = (status.provider, status.model, hash(key))
    with _lock:
        if cache_key not in _cached:
            _cached.clear()
            _cached[cache_key] = PROVIDERS[status.provider](key, status.model)  # type: ignore[index]
        return _cached[cache_key]


def set_client_for_tests(client: LLMClient | None) -> None:
    """Install a fake client (tests); ``None`` forces the fallbacks. Undo: ``clear_override``."""
    _override.append(client)


def clear_override() -> None:
    _override.clear()

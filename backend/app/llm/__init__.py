"""LLM provider, configured by environment variables (HENA_LLM_PROVIDER, _API_KEY, _MODEL).

Everything that uses an LLM has a non-LLM fallback (rules or templates), used when no
key is set, when HENA_LLM_PROVIDER=none, or when a call fails. Only synthetic data is
ever sent to the provider. The API key is never logged, stored or returned.
"""

from app.llm.client import LLMClient, LLMError, get_client, llm_status

__all__ = ["LLMClient", "LLMError", "get_client", "llm_status"]

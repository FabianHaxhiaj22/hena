"""Analyse one document in the requested mode, with the rule-based fallback.

Modes: "auto" (LLM if configured, else rules), "rules", "llm" (LLM only; a failed call
is recorded, not replaced). In "auto", a failed LLM call falls back to the rules and the
reason is kept in ``fallback_reason``.
"""

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from app.documents import llm as llm_extract
from app.documents import rules
from app.llm.client import LLMClient, LLMError


@dataclass
class Analysis:
    mode: str  # what produced the values: "llm" or "rules" (or "none" if the LLM failed)
    model_version: str
    extraction: rules.Extraction
    provider: str | None = None
    llm_model: str | None = None
    notes: list[str] = field(default_factory=list)
    fallback_reason: str | None = None


def unit_price(winning_bid: Decimal | float | None, quantity: float | None) -> Decimal | None:
    """Derived unit price = winning bid / quantity (lekë per unit), when both are known."""
    if winning_bid is None or not quantity or quantity <= 0:
        return None
    value = Decimal(str(winning_bid)) / Decimal(str(quantity))
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def analyze_text(text: str, mode: str, client: LLMClient | None) -> Analysis:
    if mode not in {"auto", "rules", "llm"}:
        raise ValueError(f"unknown mode {mode!r}")
    if mode in {"auto", "llm"} and client is not None:
        try:
            ex, notes = llm_extract.extract(client, text)
            return Analysis(
                "llm",
                llm_extract.version(client.model),
                ex,
                client.provider,
                client.model,
                notes,
            )
        except LLMError as e:
            if mode == "llm":
                return Analysis(
                    "none",
                    llm_extract.version(client.model),
                    rules.Extraction(),
                    client.provider,
                    client.model,
                    fallback_reason=str(e),
                )
            reason = f"LLM: {e}; u përdor nxjerrja me rregulla"
            return Analysis("rules", rules.VERSION, rules.extract(text), fallback_reason=reason)
    if mode == "llm":
        return Analysis(
            "none", "docs-llm", rules.Extraction(), fallback_reason="nuk ka çelës API për LLM"
        )
    reason = "nuk ka çelës API për LLM" if mode == "auto" else None
    return Analysis("rules", rules.VERSION, rules.extract(text), fallback_reason=reason)

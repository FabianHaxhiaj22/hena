"""LLM extraction from a criteria document, with a grounding check on every value.

The model answers in a fixed JSON schema and must copy its evidence verbatim from the
document. ``ground`` then keeps only what the document supports:
- the quantity only if its evidence is a passage of the document and contains the number,
- each tailored requirement only if its text is a passage of the document,
- a brand only if it appears in the document.
Anything dropped is counted in the analysis notes. So the LLM can miss things, but it
cannot add a quantity or a requirement that is not in the text.
"""

import hashlib
import re

from app.documents.rules import UNITS, Extraction, Requirement, fold, parse_number
from app.llm.client import LLMClient

PROMPT_VERSION = "1"

SYSTEM = """You analyse Albanian public-procurement criteria documents ("dokumentet e \
tenderit"). All documents are synthetic; every name in them is fictional.

Extract:
1. item: the main item being bought, as written in the document.
2. quantity and unit: the TOTAL quantity of that item the contracting authority asks for,
   and its unit (e.g. copë, flakon, kuti). Not delivery deadlines, warranty months,
   number of instalments, pack contents, money amounts or turnover requirements.
   quantity_evidence: copy the exact line or sentence of the document stating it.
   Albanian numbers may use "." or a space as thousands separator ("1.200" = 1200).
3. tailored_requirements: requirements that restrict competition to one supplier or brand:
   - a named brand, model or manufacturer WITHOUT "ose ekuivalent" (or equivalent wording),
   - compatibility ONLY with one specific device,
   - exact dimensions or weight with no tolerance,
   - being the authorised distributor of one named manufacturer.
   Do NOT include brands cited "ose ekuivalent", general standards (CE, ISO), or general
   requirements to be authorised by "the manufacturer". Copy each requirement's text
   exactly as it appears; give the brand if one is named (else null) and a short reason
   in Albanian.

Use only the document. If something is not stated, return null (or an empty list).
Never invent values."""

SCHEMA = {
    "type": "object",
    "properties": {
        "item": {"type": ["string", "null"]},
        "quantity": {"type": ["number", "null"]},
        "unit": {"type": ["string", "null"]},
        "quantity_evidence": {"type": ["string", "null"]},
        "tailored_requirements": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "brand": {"type": ["string", "null"]},
                    "reason": {"type": "string"},
                },
                "required": ["text", "brand", "reason"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["item", "quantity", "unit", "quantity_evidence", "tailored_requirements"],
    "additionalProperties": False,
}


def version(model: str) -> str:
    body = f"{PROMPT_VERSION}|{SYSTEM}|{SCHEMA}".encode()
    return f"docs-llm-{PROMPT_VERSION}-{hashlib.sha256(body).hexdigest()[:8]}:{model}"


def _squash(text: str) -> str:
    """For substring checks: folded, punctuation and whitespace collapsed."""
    return re.sub(r"[\s|*•\-–]+", " ", fold(text)).strip(" .;:")


def _numbers(text: str) -> set[int]:
    return {parse_number(m) for m in re.findall(r"\d{1,3}(?:[. ]\d{3})+|\d+", text)}


def canonical_unit(unit: str | None) -> str | None:
    if not unit:
        return None
    return UNITS.get(fold(unit).strip(" ."), unit.strip())


def ground(raw: dict, text: str) -> tuple[Extraction, list[str]]:
    doc = _squash(text)
    notes: list[str] = []
    q, unit, evidence = raw.get("quantity"), raw.get("unit"), raw.get("quantity_evidence")
    if q is not None:
        ok = bool(evidence) and _squash(evidence) in doc and int(round(q)) in _numbers(evidence)
        if not ok:
            notes.append("sasia u hoq: nuk mbështetet nga teksti i dokumentit")
            q, unit, evidence = None, None, None
    reqs = []
    for r in raw.get("tailored_requirements") or []:
        t = (r.get("text") or "").strip()
        if not t or _squash(t) not in doc:
            notes.append("një kërkesë u hoq: teksti nuk gjendet në dokument")
            continue
        brand = r.get("brand")
        if brand and fold(brand) not in fold(text):
            brand = None
        reqs.append(Requirement(t, (r.get("reason") or "").strip() or "kërkesë e kufizuar", brand))
    item = raw.get("item")
    if item and _squash(item) not in doc:
        item = None
    return (
        Extraction(
            item=item,
            quantity=float(q) if q is not None else None,
            unit=canonical_unit(unit) if q is not None else None,
            quantity_evidence=evidence,
            tailored_requirements=reqs,
        ),
        notes,
    )


def extract(client: LLMClient, text: str) -> tuple[Extraction, list[str]]:
    """Raises LLMError when the call gives no usable answer."""
    raw = client.complete_json(SYSTEM, f"Dokumenti:\n\n{text}", SCHEMA, max_tokens=2048)
    return ground(raw, text)

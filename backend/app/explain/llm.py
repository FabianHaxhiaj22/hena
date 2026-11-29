"""The LLM explanation, and the check that it claims nothing that is not in the facts.

The model gets the facts as JSON and the template text, and must answer with short
paragraphs in plain Albanian. ``check`` then rejects the answer if
- it contains a number that is not in the facts or in the template text, or
- it contains a capitalised name (not at the start of a sentence) that does not appear
  in the facts or the template, apart from a short list of ordinary words.
A rejected answer is replaced by the template text, and the reason is returned. The
disclaimer is always appended by the code, never left to the model.
"""

import json
import re

from app.explain.template import DISCLAIMER
from app.llm.client import LLMClient, LLMError

SYSTEM = """Ti shpjegon në shqip të thjeshtë, për një qytetar pa njohuri teknike, pse një \
tender publik në shëndetësi ka marrë sinjale rreziku. Të dhënat janë sintetike.

Rregulla:
- Përdor VETËM faktet që të jepen. Mos shto asnjë numër, emër, datë ose arsye tjetër.
- Mos thuaj kurrë që ka korrupsion ose mashtrim: këto janë sinjale rreziku, jo prova.
- Shpjego çfarë do të thotë secili sinjal me fjalë të thjeshta.
- 3 deri në 6 paragrafë të shkurtër. Pa tituj, pa lista me pika.
Përgjigju në JSON: {"paragraphs": ["...", "..."]}."""

SCHEMA = {
    "type": "object",
    "properties": {"paragraphs": {"type": "array", "items": {"type": "string"}}},
    "required": ["paragraphs"],
    "additionalProperties": False,
}

# Capitalised words that may appear without being in the facts.
ALLOWED_WORDS = {
    "Tenderi", "Tender", "Modeli", "Ky", "Kjo", "Në", "Sipas", "Por", "Megjithatë",
    "Fituesi", "Institucioni", "Dokumenti", "Klasifikuesi", "Çmimi", "Shpenzimet", "KPP",
    "HHI", "Rezultati", "Kompania", "Oferta", "Pra", "Edhe", "Gjithashtu", "Për",
    "Kur", "Nëse", "Ai", "Ajo", "Ata", "Komisioni", "Prokurimit", "Publik", "Shqipëri",
    "Arsyet", "Sinjali", "Sinjalet", "Lekë", "Nga", "Dhe", "Një", "Asnjë", "Ndërsa",
}  # fmt: skip

_NUM = re.compile(r"\d+(?:[.\s]\d{3})*(?:,\d+)?|\d+(?:\.\d+)?")
_CAP = re.compile(r"\b([A-ZËÇ][\wëçËÇ\-]{1,})")


def _values(text: str) -> set[float]:
    out = set()
    for m in _NUM.findall(text):
        s = m.replace(" ", "")
        if "," in s:  # Albanian decimal comma, "." or space as thousands separator
            s = s.replace(".", "").replace(",", ".")
        elif re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
            s = s.replace(".", "")
        try:
            out.add(round(float(s), 2))
        except ValueError:
            continue
    return out


def check(paragraphs: list[str], facts: dict, template_text: str) -> str | None:
    """None if the answer is grounded, else why it was rejected."""
    source = json.dumps(facts, ensure_ascii=False) + "\n" + template_text
    allowed = _values(source) | {100.0, 1.0}
    lowered = source.lower()
    for p in paragraphs:
        extra = _values(p) - allowed
        if extra:
            return f"numër që nuk është në të dhëna: {sorted(extra)[0]:g}"
        for sentence in re.split(r"(?<=[.!?])\s+", p):
            for m in _CAP.finditer(sentence):
                if m.start() == 0:
                    continue
                w = m.group(1)
                if w not in ALLOWED_WORDS and w.lower() not in lowered:
                    return f"emër që nuk është në të dhëna: {w}"
    return None


def write(
    client: LLMClient, facts: dict, template_paragraphs: list[str]
) -> tuple[list[str], str | None]:
    """The LLM paragraphs, or the template with the reason it was used instead."""
    template_text = "\n".join(template_paragraphs)
    user = (
        "Faktet (JSON):\n"
        + json.dumps(facts, ensure_ascii=False, indent=1)
        + "\n\nShpjegimi me shabllon (vetëm këto fakte):\n"
        + template_text
    )
    try:
        raw = client.complete_json(SYSTEM, user, SCHEMA, max_tokens=1500)
    except LLMError as e:
        return [*template_paragraphs, DISCLAIMER], f"LLM: {e}"
    paras = [p.strip() for p in raw.get("paragraphs", []) if isinstance(p, str) and p.strip()]
    if not paras:
        return [*template_paragraphs, DISCLAIMER], "LLM: përgjigje bosh"
    paras = [p for p in paras if p != DISCLAIMER]
    problem = check(paras, facts, template_text)
    if problem:
        return [*template_paragraphs, DISCLAIMER], f"LLM u refuzua: {problem}"
    return [*paras, DISCLAIMER], None

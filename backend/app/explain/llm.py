"""The LLM explanation, and the check that it claims nothing that is not in the facts.

The model gets the facts as JSON and the template text, and must answer with short
paragraphs in plain Albanian. ``check`` then rejects the answer if
- it contains a number that is not in the facts or in the template text, or
- it contains a proper name that is not in the facts or the template.

A proper name is a capitalised word that is not at the start of a sentence. It passes
when the same word is in the facts in any case form (Albanian adds endings: "Spitalin",
"Spitalit" and "Spitali" are one word), or when it is an ordinary noun that the model
merely capitalised ("Spitali", "Institucioni", "Kompania"). Only invented names fail,
such as a company, place or institution that the facts never mention.
A rejected answer is replaced by the template text, and a reason code from
``app.llm.client.REASONS`` is returned; what exactly failed goes to the server log only.
The disclaimer is always appended by the code, never left to the model.
"""

import json
import logging
import re

from app.explain.template import DISCLAIMER
from app.llm.client import LLMClient, LLMError, reason_code

log = logging.getLogger("hena.explain")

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

# Capitalised words that may appear without being in the facts: function words that
# start a clause after a comma or colon, and acronyms the explanation may use.
ALLOWED_WORDS = {
    "Ky", "Kjo", "Këto", "Këta", "Në", "Sipas", "Por", "Megjithatë", "Pra", "Edhe",
    "Gjithashtu", "Për", "Kur", "Nëse", "Ai", "Ajo", "Ata", "Nga", "Dhe", "Një", "Asnjë",
    "Ndërsa", "Kështu", "Prandaj", "Domethënë", "Shqipëri", "Shqipërisë", "KPP", "HHI",
    "NIPT", "SHAP", "LLM", "AUC",
}  # fmt: skip

# Ordinary nouns (stems) of procurement and health care. Capitalised, they are still
# not names: "Spitali" or "Komisioni" says nothing the facts would need to back up.
ORDINARY_STEMS = {
    "spital", "tender", "institucion", "kompani", "fitues", "ofertues", "ofert", "fond",
    "procedur", "ankes", "komision", "prokurim", "publik", "model", "rezultat", "rrezik",
    "sinjal", "tregues", "arsy", "dokument", "kërkes", "çmim", "sasi", "shpenzim",
    "klasifikues", "furnitor", "blerës", "kontrat", "vler", "afat", "nënsektor", "qendr",
    "njësi", "shëndetësi", "shërbim", "maternitet", "laborator", "barn", "ilaç", "material",
    "pajisj", "lekë", "lek", "rotacion", "pronar", "rrjet", "konkurrenc", "autoritet",
}  # fmt: skip

# Albanian case, plural and article endings, longest first.
_ENDINGS = sorted(
    [
        "ave", "ëve", "ive", "eve", "së", "ës", "in", "it", "ën", "ët", "et", "at", "ve",
        "ja", "në", "ra", "rat", "ut", "un", "a", "e", "i", "u", "ë", "t", "n", "s",
    ],
    key=len,
    reverse=True,
)  # fmt: skip

_NUM = re.compile(r"\d+(?:[.\s]\d{3})*(?:,\d+)?|\d+(?:\.\d+)?")
_CAP = re.compile(r"\b([A-ZËÇ][\wëçËÇ\-]{1,})")
_WORD = re.compile(r"[\wëçËÇ]+")
# A new sentence or clause starts after . ! ? : ; a dash, a quote or a bracket.
_SENTENCE = re.compile(r"(?<=[.!?:;])\s+|\s+[—–-]\s+|[«»\"“”(]\s*")


def _stem(word: str) -> str:
    """The word without its ending: "Spitalin", "Spitalit" and "Spitali" give "spital"."""
    w = word.lower()
    for end in _ENDINGS:
        if w.endswith(end) and len(w) - len(end) >= 4:
            return w[: -len(end)]
    return w


def _ordinary(stem: str) -> bool:
    # A stem may keep up to two letters of a longer ending ("spitalet" -> "spitale").
    return any(
        stem == o or (stem.startswith(o) and len(stem) - len(o) <= 2) for o in ORDINARY_STEMS
    )


def _known(word: str, source_lower: str, source_stems: set[str]) -> bool:
    """Whether a capitalised word is backed by the facts or is not a name at all."""
    if word in ALLOWED_WORDS or word.lower() in source_lower:
        return True
    stem = _stem(word)
    return stem in source_stems or _ordinary(stem)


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
    stems = {_stem(w) for w in _WORD.findall(source)}
    for p in paragraphs:
        extra = _values(p) - allowed
        if extra:
            return f"numër që nuk është në të dhëna: {sorted(extra)[0]:g}"
        for sentence in _SENTENCE.split(p):
            sentence = sentence.strip()
            for m in _CAP.finditer(sentence):
                if m.start() == 0:
                    continue
                w = m.group(1)
                if not _known(w, lowered, stems):
                    return f"emër që nuk është në të dhëna: {w}"
    return None


def write(
    client: LLMClient, facts: dict, template_paragraphs: list[str]
) -> tuple[list[str], str | None]:
    """The LLM paragraphs, or the template with the reason code it was used instead."""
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
        log.warning("explanation: LLM call failed (%s), using the template", e)
        return [*template_paragraphs, DISCLAIMER], reason_code(e.code)
    paras = [p.strip() for p in raw.get("paragraphs", []) if isinstance(p, str) and p.strip()]
    if not paras:
        log.warning("explanation: empty LLM answer, using the template")
        return [*template_paragraphs, DISCLAIMER], reason_code("empty_answer")
    paras = [p for p in paras if p != DISCLAIMER]
    problem = check(paras, facts, template_text)
    if problem:
        log.info("explanation: LLM answer rejected (%s), using the template", problem)
        return [*template_paragraphs, DISCLAIMER], reason_code("guard_rejected")
    return [*paras, DISCLAIMER], None

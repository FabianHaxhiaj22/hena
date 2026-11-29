"""Rule-based extraction from a criteria document: the fallback when no LLM is available.

Quantity: every number written directly before a unit word ("1.200 copë", "250 (flakon)")
or next to a unit in a table row is a candidate. Candidates are scored by the words on
their line: "sasi", "gjithsej", "numri i njësive", "furnizohen" raise the score;
"garanci", "afat", "ditë", "muaj", "këste", "lekë", "xhiro", "në kuti" (pack contents)
lower it. The best candidate wins.

Tailored requirements: a requirement is flagged when it
- names a brand, model or maker ("markës X", "modeli Y", "prodhuesit X") and does not
  allow an equivalent ("ose ekuivalent", "ose të barasvlershëm"),
- demands compatibility *only* with one device,
- demands exact dimensions or weight with no tolerance, or
- demands the authorised distributor of one named maker.
A brand cited "ose ekuivalent" is a legitimate reference and is not flagged.

The rules use general Albanian procurement vocabulary, not the generator's sentences,
but were written by the same team: see the explainer's limitations.
"""

import re
import unicodedata
from dataclasses import asdict, dataclass, field

VERSION = "docs-rules-1.0"

# Unit forms (without diacritics, lower case) -> canonical unit.
UNITS: dict[str, str] = {
    "cope": "copë",
    "copa": "copë",
    "cop": "copë",
    "njesi": "copë",
    "flakon": "flakon",
    "flakone": "flakon",
    "flakona": "flakon",
    "ampula": "ampulë",
    "ampule": "ampulë",
    "bidon": "bidon",
    "bidone": "bidon",
    "kit": "kit",
    "kite": "kit",
    "set": "set",
    "sete": "set",
    "kuti": "kuti",
    "pako": "pako",
    "paketa": "pako",
    "pakete": "pako",
    "pale": "palë",
    "bombole": "bombolë",
    "bombola": "bombolë",
    "shishe": "shishe",
    "liter": "litër",
    "litra": "litër",
    "l": "litër",
    "kg": "kg",
    "kilogram": "kg",
    "ton": "ton",
    "tone": "ton",
    "racion": "racion",
    "racione": "racion",
    "doza": "dozë",
    "doze": "dozë",
    "tableta": "tabletë",
    "rrotull": "rrotull",
    "rrotulla": "rrotull",
}
# A number: thousands separated by "." or a space ("1.200", "1 200"), or plain digits.
# Not part of a decimal ("0,9"), a percentage, a size ("35 × 43") or a code ("2-0").
NUM = r"(?<![\d,.\-])(\d{1,3}(?:[. ]\d{3})+|\d+)(?![\d,%]|\s*[x×])"
_UNIT_ALT = "|".join(sorted(map(re.escape, UNITS), key=len, reverse=True))
QTY = re.compile(NUM + r"\s*\(?\s*(" + _UNIT_ALT + r")\b")

POSITIVE = ["sasi", "gjithsej", "numri i njesive", "furnizohen", "kerkohen", "kerkuar", "total"]
NEGATIVE = [
    "garanci",
    "afat",
    "dite",
    "muaj",
    "keste",
    "lek",
    "xhiro",
    "vlere",
    "fondi",
    "skadenc",
    "ne kuti",
    "ne pako",
    "per kuti",
    "per pako",
    "temperatur",
]

EQUIVALENT = re.compile(r"ose (te )?(ekuivalent|barasvlershem|barazvlershem|njejte)|apo ekuivalent")
BRAND_CUE = re.compile(r"\b(markes|marka|markë|modeli|modelit|prodhuesit|prodhuesi)\b")
ONLY = re.compile(r"\b(vetem|ekskluzivisht|vetëm)\b")
COMPATIBLE = re.compile(r"kompatib|perputhsh|i pershtatshem vetem|funksionon vetem")
EXACT = re.compile(r"\bsaktesisht\b.*\d|pa (asnje )?toleranc|tolerance 0\b")
DISTRIBUTOR = re.compile(r"distributor\w* (i|e) autorizuar\w* (i|e) (prodhuesit|markes)")
# A capitalised word that could be a brand, after a cue word (original text, diacritics kept).
BRAND_AFTER = re.compile(
    r"(?:markës|markes|marka|prodhuesit|pajisjen|aparatin|analizuesin|sistemin|modeli)"
    r"\s+([A-ZËÇ][\wëçËÇ\-]+)"
)


def fold(text: str) -> str:
    """Lower case without diacritics, for matching cue words."""
    s = unicodedata.normalize("NFKD", text)
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def parse_number(s: str) -> int:
    return int(re.sub(r"[. ]", "", s))


@dataclass
class Requirement:
    text: str
    reason: str
    brand: str | None = None


@dataclass
class Extraction:
    item: str | None = None
    quantity: float | None = None
    unit: str | None = None
    quantity_evidence: str | None = None
    tailored_requirements: list[Requirement] = field(default_factory=list)

    @property
    def tailored(self) -> bool:
        return bool(self.tailored_requirements)

    def as_dict(self) -> dict:
        d = asdict(self)
        d["tailored"] = self.tailored
        return d


def _line_score(line: str) -> int:
    f = fold(line)
    score = sum(3 for w in POSITIVE if w in f)
    score -= sum(3 for w in NEGATIVE if w in f)
    if f.lstrip().startswith("- "):  # a bullet in a spec/terms list
        score -= 1
    return score


def _table_candidates(line: str) -> list[tuple[int, str]]:
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    if len(cells) < 3:
        return []
    units = [UNITS[fold(c)] for c in cells if fold(c) in UNITS]
    nums = [c for c in cells if re.fullmatch(r"\d{1,3}(?:[. ]\d{3})+|\d+", c)]
    if units and nums:
        return [(parse_number(nums[-1]), units[0])]
    return []


def extract_quantity(text: str) -> tuple[float | None, str | None, str | None]:
    best: tuple[int, int, float, str, str] | None = None  # (score, -line no, q, unit, line)
    lines = text.splitlines()
    header = next(
        (i for i, ln in enumerate(lines) if re.search(r"\|\s*sasia\s*\|", fold(ln))), None
    )
    for i, line in enumerate(lines):
        cands: list[tuple[float, str, int]] = []
        for m in QTY.finditer(fold(line)):
            cands.append((parse_number(m.group(1)), UNITS[m.group(2)], 0))
        if "|" in line:
            bonus = 3 if header is not None and i > header else 0
            cands += [(q, u, bonus) for q, u in _table_candidates(line)]
        for q, unit, bonus in cands:
            score = _line_score(line) + bonus
            key = (score, -i, q, unit, line.strip())
            if best is None or key[:2] > best[:2]:
                best = key
    if best is None or best[0] < 0:
        return None, None, None
    return float(best[2]), best[3], best[4]


def extract_item(text: str) -> str | None:
    for line in text.splitlines():
        m = re.match(r"\s*artikulli\s*:\s*(.+?)\.?\s*$", line, flags=re.IGNORECASE)
        if m:
            return m.group(1).strip()
    return None


def _sentences(text: str) -> list[str]:
    out = []
    for line in text.splitlines():
        line = line.strip().lstrip("-•* ").strip()
        if line:
            out += [s.strip() for s in re.split(r"(?<=[.;])\s+(?=[A-ZËÇ])", line) if s.strip()]
    return out


def _brand(sentence: str) -> str | None:
    m = BRAND_AFTER.search(sentence)
    return m.group(1).rstrip(".,;") if m else None


def find_tailored(text: str) -> list[Requirement]:
    found = []
    for s in _sentences(text):
        f = fold(s)
        if EQUIVALENT.search(f):
            continue  # an equivalent is allowed: a legitimate reference
        brand = _brand(s)
        if DISTRIBUTOR.search(f) and brand:
            found.append(Requirement(s, "distributor i autorizuar i një prodhuesi të vetëm", brand))
        elif ONLY.search(f) and COMPATIBLE.search(f):
            found.append(Requirement(s, "përputhshmëri vetëm me një pajisje të caktuar", brand))
        elif EXACT.search(f):
            found.append(Requirement(s, "përmasa ose peshë e saktë pa tolerancë", None))
        elif BRAND_CUE.search(f) and brand and "certifikat" not in f:
            found.append(Requirement(s, "markë/model i caktuar pa 'ose ekuivalent'", brand))
    return found


def extract(text: str) -> Extraction:
    q, unit, evidence = extract_quantity(text)
    return Extraction(
        item=extract_item(text),
        quantity=q,
        unit=unit,
        quantity_evidence=evidence,
        tailored_requirements=find_tailored(text),
    )

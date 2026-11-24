"""Cleaning helpers for Albanian procurement data.

Rules: parse what is there, keep anything missing or unparseable as None
(never guess), and never keep names of individual people.
"""

import hashlib
import hmac
import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

_SPACES = re.compile(r"[\s  ]+")
_NUMBER = re.compile(r"^-?\d+(?:\.\d+)?$")


def clean_text(value: object) -> str | None:
    """Collapse whitespace; empty strings and placeholders become None."""
    if value is None:
        return None
    s = _SPACES.sub(" ", str(value)).strip()
    if s.lower() in {"", "-", "--", "n/a", "na", "null", "none", "nuk ka", "s'ka"}:
        return None
    return s


def parse_amount(value: object) -> Decimal | None:
    """Parse Albanian-formatted amounts.

    "57 979 621,00" -> 57979621.00, "57.979.621,00" -> 57979621.00,
    "1 234,5 lekë" -> 1234.5, 57979621 -> 57979621. Anything ambiguous -> None.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int | float | Decimal):
        return Decimal(str(value))
    s = clean_text(value)
    if s is None:
        return None
    s = re.sub(r"(?i)\s*(lek[ëe]?|all|eur|euro|€)\s*$", "", s)
    s = s.replace(" ", "").replace("'", "")
    if "," in s and "." in s:
        # The last separator is the decimal one: 57.979.621,00 or 57,979,621.00
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    else:
        for sep in (",", "."):
            if s.count(sep) > 1:
                s = s.replace(sep, "")  # 57.979.621 / 57,979,621: thousands separators
            elif s.count(sep) == 1:
                if len(s.rpartition(sep)[2]) == 3:
                    return None  # "1,234" / "1.234": thousands or decimals? Don't guess.
                s = s.replace(sep, ".")  # "1234,50" -> 1234.50
    if not _NUMBER.match(s):
        return None
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


_DMY = re.compile(r"^(\d{1,2})[-./](\d{1,2})[-./](\d{4})(?:[ T,]+(\d{1,2}):(\d{2}))?")
_ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")


def parse_date(value: object) -> date | None:
    """Parse dd-mm-yyyy / dd.mm.yyyy / dd/mm/yyyy and ISO dates; invalid -> None."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    s = clean_text(value)
    if s is None:
        return None
    try:
        if m := _ISO.match(s):
            return date(int(m[1]), int(m[2]), int(m[3]))
        if m := _DMY.match(s):
            return date(int(m[3]), int(m[2]), int(m[1]))
    except ValueError:
        return None
    return None


def parse_datetime(value: object) -> datetime | None:
    s = clean_text(value)
    if s is None:
        return None
    if m := _DMY.match(s):
        try:
            hh, mm = (int(m[4]), int(m[5])) if m[4] else (0, 0)
            return datetime(int(m[3]), int(m[2]), int(m[1]), hh, mm)
        except ValueError:
            return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


# NIPT/NUIS: a letter, 8 digits, a letter (e.g. K12345678A).
_NIPT = re.compile(r"\b([A-Z]\d{8}[A-Z])\b")


def normalize_nipt(value: object) -> str | None:
    """Return the NIPT in canonical form (upper case, no spaces), or None if invalid."""
    s = clean_text(value)
    if s is None:
        return None
    s = re.sub(r"(?i)^(AL-)?(QKB-)?", "", s.replace(" ", "")).upper()
    m = _NIPT.search(s)
    return m.group(1) if m else None


def normalize_name(value: object) -> str | None:
    """Key for matching institution/company names: no accents, case, punctuation."""
    s = clean_text(value)
    if s is None:
        return None
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r"[\"'“”„«»`´‘’]", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s or None


# Legal-form or business markers. A company name without one could be a sole trader,
# i.e. a person's own name, which Hëna must never display.
_LEGAL_ENTITY = re.compile(
    r"(?i)\b(sh\.?\s?p\.?\s?k|sh\.?\s?a|shpk|sha|ltd|llc|gmbh|s\.?r\.?l|s\.?p\.?a|"
    r"inc|corp|b\.?v|d\.?o\.?o|a\.?g|plc|jsc|ojsc|s\.?a|company|group|grup|"
    r"konsorcium|bashkim|joint venture|j\.?v|holding|pharma|medical|trade|"
    r"international|construction|sistem|systems|solutions|service|services|"
    r"center|qendra|klinika|laborator|farmaci|distribution)\b"
)


def safe_company_name(name: object, nipt: str | None) -> tuple[str, bool]:
    """Return (display name, was_redacted).

    Names without a legal-form/business marker may be a natural person (sole trader).
    They're replaced by a neutral label with the NIPT; the raw source stays in the
    cache only.
    """
    s = clean_text(name)
    if s and _LEGAL_ENTITY.search(s):
        return s, False
    label = f"Operator ekonomik {nipt}" if nipt else "Operator ekonomik (pa NIPT)"
    return label, True


def owner_key(person_name: str, secret: str) -> str:
    """Keyed hash of a person's name for 'pronar i përbashkët' links (name never stored)."""
    norm = normalize_name(person_name) or ""
    return hmac.new(secret.encode(), norm.encode(), hashlib.sha256).hexdigest()

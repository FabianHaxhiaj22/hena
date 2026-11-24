"""Fictional names and identifiers.

Place names are built from syllables and checked against the list of real place
and institution names in real_names_blocklist.txt. Company brands are invented the
same way. Identifiers use a SIN… format that can never be a valid Albanian NIPT
(letter + 8 digits + letter).
"""

import random
import re
import unicodedata
from pathlib import Path

BLOCKLIST_FILE = Path(__file__).with_name("real_names_blocklist.txt")

_ONSET = [
    "Bar",
    "Bel",
    "Bre",
    "Dal",
    "Der",
    "Dol",
    "Fal",
    "Fer",
    "Gal",
    "Gor",
    "Kal",
    "Kar",
    "Kel",
    "Lar",
    "Lin",
    "Lor",
    "Mar",
    "Mel",
    "Mir",
    "Nar",
    "Nel",
    "Ral",
    "Ren",
    "Sel",
    "Sor",
    "Tal",
    "Ter",
    "Val",
    "Vel",
    "Ver",
    "Zal",
    "Zer",
    "Zor",
]
_MID = ["a", "e", "i", "o", "u", "ë", "an", "en", "in", "or", "ar"]
_CODA = [
    "dina",
    "gora",
    "lina",
    "mira",
    "nica",
    "rina",
    "sela",
    "tina",
    "vona",
    "zana",
    "dova",
    "lesh",
    "mesh",
    "nesh",
    "rash",
    "tesh",
    "vesh",
    "zesh",
]

_BRAND_A = [
    "Alto",
    "Aura",
    "Bio",
    "Cento",
    "Delta",
    "Equi",
    "Flora",
    "Helio",
    "Iris",
    "Kora",
    "Luma",
    "Medi",
    "Nova",
    "Opti",
    "Pura",
    "Quanta",
    "Rila",
    "Sana",
    "Tera",
    "Ulma",
    "Vita",
    "Xeno",
    "Zeta",
]
_BRAND_B = [
    "lix",
    "dor",
    "nex",
    "vant",
    "mora",
    "tek",
    "zia",
    "lon",
    "quis",
    "rex",
    "vel",
    "sana",
    "dia",
    "mex",
    "nova",
    "tara",
]
_BRAND_C = ["ara", "ena", "ika", "ora", "una", "ira", "eta", "ova"]
_BRAND_DOMAIN = {
    "imazheria": ["Imaging", "Radiomed", "Diagnostika"],
    "laboratori": ["Lab", "Diagnostics", "Reagent"],
    "pediatria": ["Neo", "Kids Care", "Pediamed"],
    "onkologjia": ["Onco", "Pharma", "Oncomed"],
    "kardiologjia": ["Cardio", "Vascular", "Heartmed"],
    "anestezi_reanimacion": ["Gas", "Respira", "Anestezi"],
    "kirurgjia_sallat": ["Surgical", "Medtech", "Chirurg"],
    "ilacet_pergjithshme": ["Farma", "Pharma", "Medica"],
    "tjeter": ["Trade", "Service", "Construction", "Food", "Clean", "Energy", "Logistics"],
}
_LEGAL = ["SHPK", "SHPK", "SHPK", "SHA"]


def normalize(name: str) -> str:
    s = unicodedata.normalize("NFKD", name)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def load_blocklist() -> set[str]:
    lines = BLOCKLIST_FILE.read_text(encoding="utf-8").splitlines()
    return {normalize(x) for x in lines if x.strip() and not x.startswith("#")}


def _tokens_blocked(name: str, blocked_tokens: set[str]) -> bool:
    return any(tok in blocked_tokens for tok in normalize(name).split())


class NameFactory:
    def __init__(self, rng: random.Random):
        self.rng = rng
        self.blocked = load_blocklist()
        # Single-word real names (municipalities, cities) must not appear as any token.
        self.blocked_tokens = {b for b in self.blocked if " " not in b}
        self.used: set[str] = set()
        self._nipt = 0

    def _unique(self, make) -> str:
        for _ in range(10_000):
            name = make()
            key = normalize(name)
            if (
                key in self.used
                or key in self.blocked
                or _tokens_blocked(name, self.blocked_tokens)
            ):
                continue
            self.used.add(key)
            return name
        raise RuntimeError("could not generate a unique fictional name")

    def place(self) -> str:
        r = self.rng
        return self._unique(lambda: r.choice(_ONSET) + r.choice(_MID) + r.choice(_CODA))

    def company(self, subsector: str) -> str:
        r = self.rng

        def make() -> str:
            # Three parts make collisions with real company names very unlikely; the local
            # test against real names (data/raw) is the safety net.
            brand = r.choice(_BRAND_A) + r.choice(_BRAND_B) + r.choice(_BRAND_C)
            return f"{brand} {r.choice(_BRAND_DOMAIN[subsector])} {r.choice(_LEGAL)}"

        return self._unique(make)

    def nipt(self) -> str:
        """Synthetic tax ID, e.g. SIN0000042: never a valid NIPT format."""
        self._nipt += 1
        return f"SIN{self._nipt:07d}"

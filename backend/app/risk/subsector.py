"""Rule-based subsector assignment (keywords in the title, then CPV prefix).

The risk score is normalised within a subsector, so every tender needs one. This is the
keyword-rule baseline. The trained classifier (TF-IDF + logistic regression) is the next
part of Phase 3. Rules only look at the tender's own title and CPV code.
"""

import re
import unicodedata

KEYWORDS: dict[str, list[str]] = {
    "imazheria": [
        "radiolog",
        "tomograf",
        "rezonanc",
        "ekograf",
        "imazheri",
        "kontrast",
        "rontgen",
        "rreze x",
        "mamograf",
        "doppler",
    ],
    "laboratori": [
        "reagent",
        "laborator",
        "hematolog",
        "biokimi",
        "mikrobiolog",
        "provez",
        "analizues",
    ],
    "pediatria": ["pediatri", "neonat", "inkubator", "qumesht formule", "femij"],
    "onkologjia": ["onkolog", "citostatik", "kimioterapi", "radioterapi", "akselerator"],
    "kardiologjia": ["kardio", "stent", "pacemaker", "angiograf", "ekg", "holter", "koronar"],
    "anestezi_reanimacion": ["anestez", "reanimacion", "ventilator", "gazra medicinal", "oksigjen"],
    "kirurgjia_sallat": [
        "kirurgj",
        "salla e operacion",
        "sallat e operacion",
        "fije",
        "sutur",
        "protez",
        "ortoped",
        "fasho",
        "garza",
        "instrument",
    ],
    "ilacet_pergjithshme": [
        "barna",
        "ilac",
        "antibiotik",
        "solucion",
        "infuziv",
        "analgjezik",
        "medikament",
        "rimbursueshm",
    ],
    "tjeter": [
        "karburant",
        "pastrim",
        "ushqim",
        "mirembajtje e ndertes",
        "ruajtje",
        "sigurise",
        "kancelari",
        "higjieno",
        "ngrohj",
        "lavanderi",
        "tekstil",
    ],
}
CPV_PREFIX: list[tuple[str, str]] = [
    ("336968", "imazheria"),
    ("33111", "imazheria"),
    ("33112", "imazheria"),
    ("33696", "laboratori"),
    ("38434", "laboratori"),
    ("33793", "laboratori"),
    ("33192", "pediatria"),
    ("15882", "pediatria"),
    ("33652", "onkologjia"),
    ("33151", "onkologjia"),
    ("33182", "kardiologjia"),
    ("33123", "kardiologjia"),
    ("33172", "anestezi_reanimacion"),
    ("24111", "anestezi_reanimacion"),
    ("33157", "anestezi_reanimacion"),
    ("33162", "kirurgjia_sallat"),
    ("33169", "kirurgjia_sallat"),
    ("33141", "kirurgjia_sallat"),
    ("33183", "kirurgjia_sallat"),
    ("336", "ilacet_pergjithshme"),
]
DEFAULT = "tjeter"


def _text(value: object) -> str:
    """Missing values (None, NaN) become an empty string."""
    return value if isinstance(value, str) else ""


def _norm(text: object) -> str:
    s = unicodedata.normalize("NFKD", _text(text))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def classify(title: object, cpv: object) -> tuple[str, str]:
    """Return (subsector code, rule that decided it)."""
    t = f" {_norm(title)} "
    best, hits = None, 0
    for code, words in KEYWORDS.items():
        n = sum(1 for w in words if w in t)
        if n > hits:
            best, hits = code, n
    if best:
        return best, "title"
    code = _text(cpv).replace("-", "")
    for prefix, sub in CPV_PREFIX:
        if code.startswith(prefix):
            return sub, "cpv"
    return DEFAULT, "default"

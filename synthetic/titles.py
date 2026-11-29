"""Tender titles that are less circular: more templates, a variation step, held-out templates.

The v1–v3 generator draws every title from a few templates per subsector, written with
the same words as the keyword rules (backend/app/risk/subsector.py). A classifier tested
on those titles is tested on phrasings it has already seen. This module fixes that in
three separate steps:

1. ``TEMPLATES``: the generator's original templates plus new ones per subsector, many of
   them worded without the keyword rules' stems (e.g. "skaner CT", "tretësira").
2. ``vary``: a separate variation step applied to a template: synonyms, abbreviations,
   word order, prefixes/suffixes, small typos, missing diacritics, upper/lower case.
3. ``split_templates``: whole templates are held out per subsector (seeded, public
   seed), so a classifier trained on the "train" templates is tested on phrasings it
   never saw, not just on new random variations of seen ones.

``build_corpus`` turns this into a labelled title corpus for training and evaluating a
subsector classifier. It uses a public seed and has nothing to do with the app's dataset
or any answer key: the labels come from the template a title was made from.

    python -m synthetic.titles --out data/synthetic/title_corpus.json

``vary_dataset_titles`` applies the same step to a generated dataset (generator flag
``--title-variation``, off by default so the v1–v3 datasets stay reproducible).

Standard library only, like the generator.
"""

import argparse
import hashlib
import json
import random
import re
from collections import Counter
from pathlib import Path

from synthetic.names import load_blocklist, normalize

# The generator's templates (synthetic/generate.py: TITLES, GENERIC_TITLES), copied here
# unchanged so generate.py stays byte-for-byte the v1–v3 generator.
ORIGINAL: dict[str, list[str]] = {
    "imazheria": [
        "Blerje filmash radiologjikë",
        "Mirëmbajtje e aparaturës së tomografisë",
        "Blerje lënde kontrasti për imazherinë",
        "Blerje ekografi doppler",
        "Mirëmbajtje e aparatit të rezonancës magnetike",
    ],
    "laboratori": [
        "Blerje reagentësh për laboratorin biokimik",
        "Blerje materialesh për analizat hematologjike",
        "Blerje reagentësh për mikrobiologjinë",
        "Blerje provëzash dhe materialesh laboratorike",
        "Mirëmbajtje e analizuesve laboratorikë",
    ],
    "pediatria": [
        "Blerje qumështi formule për neonatologjinë",
        "Blerje inkubatorësh neonatalë",
        "Blerje materialesh për pavijonin e pediatrisë",
        "Blerje monitorësh për terapinë intensive neonatale",
    ],
    "onkologjia": [
        "Blerje barnash citostatike",
        "Blerje barnash për kimioterapinë",
        "Mirëmbajtje e akseleratorit linear",
        "Blerje materialesh për radioterapinë",
    ],
    "kardiologjia": [
        "Blerje stentesh koronare",
        "Blerje pacemaker-ësh",
        "Blerje materialesh për angiografinë",
        "Blerje elektrodash dhe holterësh EKG",
    ],
    "anestezi_reanimacion": [
        "Blerje gazrash medicinalë",
        "Blerje barnash anestezike",
        "Blerje ventilatorësh për reanimacionin",
        "Blerje materialesh për anestezinë",
    ],
    "kirurgjia_sallat": [
        "Blerje fijesh kirurgjikale",
        "Blerje instrumentesh kirurgjikale",
        "Blerje materialesh mjekimi (fasho, garza)",
        "Blerje pajisjesh për sallat e operacionit",
        "Blerje protezash ortopedike",
    ],
    "ilacet_pergjithshme": [
        "Blerje barnash për spitalin",
        "Blerje antibiotikësh",
        "Blerje solucionesh infuzive",
        "Blerje barnash të listës së rimbursueshme",
        "Blerje analgjezikësh dhe antiinflamatorësh",
    ],
    "tjeter": [
        "Blerje karburanti",
        "Shërbimi i pastrimit",
        "Blerje ushqimesh për pacientët",
        "Mirëmbajtje e ndërtesës",
        "Shërbimi i ruajtjes dhe sigurisë",
        "Blerje kancelarie",
        "Blerje materialesh higjieno-sanitare",
        "Riparim i sistemit të ngrohjes",
        "Blerje lavanderie dhe tekstilesh",
    ],
}
GENERIC: list[str] = [
    "Blerje materialesh mjekësore",
    "Blerje pajisjesh mjekësore",
    "Blerje mallrash për nevojat e institucionit",
]
# New templates (Phase 3.3). Written as a procurement officer might, deliberately often
# without the stems the keyword rules look for. Some are genuinely close to another
# subsector (e.g. oxygen masks for children), as real titles are.
EXTRA: dict[str, list[str]] = {
    "imazheria": [
        "Furnizim me kaseta dhe filma për aparatin e rrezeve X",
        "Shërbim servisi për skanerin CT",
        "Blerje xheli për ultratingullin",
        "Pajisje për mamografinë dixhitale",
        "Riparim i aparatit të ekografisë",
        "Blerje printeri për filmat diagnostikë",
    ],
    "laboratori": [
        "Furnizim me kite diagnostikuese për analizat e gjakut",
        "Materiale konsumi për analizatorin e urinës",
        "Blerje epruvetash dhe pipetash",
        "Kalibratorë dhe solucione kontrolli për biokiminë",
        "Blerje testesh të shpejta për glukozën",
        "Mjete për marrjen e mostrave të gjakut",
    ],
    "pediatria": [
        "Blerje pelenash për të porsalindurit",
        "Ushqim terapeutik për fëmijët e kequshqyer",
        "Pajisje fototerapie për verdhëzën e të porsalindurve",
        "Blerje biberonash dhe shishesh ushqyese",
        "Krevate dhe djepa për repartin e fëmijëve",
        "Blerje maskash oksigjeni për fëmijë",
    ],
    "onkologjia": [
        "Blerje barnash antitumorale",
        "Medikamente për trajtimin e kancerit",
        "Pompa infuzioni për terapinë onkologjike",
        "Mirëmbajtje e pajisjes së brakiterapisë",
        "Blerje imunoterapie për pacientët me tumore",
        "Dozimetra për mbrojtjen nga rrezatimi në radioterapi",
    ],
    "kardiologjia": [
        "Blerje kateterësh për kateterizimin e zemrës",
        "Furnizim me defibrilatorë automatikë",
        "Blerje valvulash zemre",
        "Monitorë EKG me 12 kanale",
        "Materiale për sallën e hemodinamikës",
        "Balona për angioplastikë",
    ],
    "anestezi_reanimacion": [
        "Furnizim me oksigjen të lëngshëm",
        "Blerje maskash laringeale dhe tubash endotrakealë",
        "Aparat anestezie me monitorim",
        "Blerje sevofluranit dhe propofolit",
        "Pajisje për terapinë intensive",
        "Filtra për qarqet e frymëmarrjes",
    ],
    "kirurgjia_sallat": [
        "Blerje dorezash sterile kirurgjikale",
        "Kapëse dhe staplere për operacione",
        "Implante për traumatologjinë",
        "Blerje tavoline operacioni",
        "Material qepjeje i resorbueshëm",
        "Bisturi dhe tehe njëpërdorimshe",
    ],
    "ilacet_pergjithshme": [
        "Furnizim me medikamente bazë",
        "Blerje paracetamoli dhe ibuprofeni",
        "Barna për sëmundjet kronike",
        "Blerje vitaminash dhe suplementesh",
        "Pomada dhe kremra dermatologjike",
        "Barna për shërbimin e urgjencës",
    ],
    "tjeter": [
        "Furnizim me naftë për gjeneratorin",
        "Shërbim catering për pacientët",
        "Blerje letre dhe tonerësh për zyrat",
        "Riparim i çatisë së godinës",
        "Shërbim dezinfektimi dhe deratizimi",
        "Mirëmbajtje e ashensorëve",
        "Blerje uniformash për stafin",
        "Transport i mbetjeve spitalore",
    ],
}
SUBSECTORS = list(ORIGINAL)
TEMPLATES: dict[str, list[str]] = {s: ORIGINAL[s] + EXTRA[s] for s in SUBSECTORS}

HOLDOUT_SEED = "hena-title-holdout-v1"  # public: which templates are held out is no secret
HOLDOUT_SHARE = 0.3
CORPUS_SEED = "hena-title-corpus-v1"  # public seed of the classifier corpus
GENERIC_SHARE = 0.08  # share of medical titles that are generic (as in the generator)

# ----------------------------------------------------------------- variation step

# Whole-word replacements (lower case keys). The first group changes the verb or the
# kind of object, the second shifts the domain vocabulary away from the keyword stems.
SYNONYMS: dict[str, list[str]] = {
    "blerje": ["furnizim me", "prokurim", "sigurim", "blerja e", "furnizimi me"],
    "furnizim": ["blerje", "prokurim"],
    "mirëmbajtje": ["servisim", "shërbim mirëmbajtjeje për", "mirëmbajtja e"],
    "shërbimi": ["shërbim", "ofrimi i shërbimit të"],
    "shërbim": ["shërbimi", "ofrim shërbimi"],
    "riparim": ["rikonstruksion", "ndërhyrje riparimi në"],
    "materialesh": ["artikujsh", "mjetesh", "materiale"],
    "materiale": ["artikuj", "mjete"],
    "barnash": ["medikamentesh", "ilaçesh", "barna"],
    "barna": ["medikamente", "ilaçe"],
    "pajisjesh": ["aparaturash", "mjetesh"],
    "pajisje": ["aparatura", "mjete"],
    "aparaturës": ["pajisjes", "makinerisë"],
    "aparatit": ["pajisjes", "aparaturës"],
    "pacientët": ["të sëmurët", "të shtruarit"],
    "laboratorin": ["laboratorit", "lab-in"],
    "laboratorike": ["laboratori"],
    "kirurgjikale": ["kirurgjike", "operatore"],
    "neonatologjinë": ["repartin e të porsalindurve", "neonatalen"],
    "imazherinë": ["diagnostikën me figurë", "radiologjinë"],
    "kimioterapinë": ["kemioterapinë", "terapinë citotoksike"],
    "antibiotikësh": ["antibakterialësh", "antibiotikëve"],
    "reagentësh": ["reaktivësh", "reagentëve"],
    "ventilatorësh": ["respiratorësh", "aparatesh ventilimi"],
    "stentesh": ["stent-esh", "stentëve"],
    "fijesh": ["fillesh", "materiali qepës"],
    "protezash": ["implantesh", "protezave"],
    "solucionesh": ["tretësirash", "solucioneve"],
    "karburanti": ["lëndë djegëse", "nafte", "benzine"],
    "pastrimit": ["higjienizimit", "pastrimit të ambienteve"],
    "ushqimesh": ["racionesh ushqimore", "ushqimi"],
    "kancelarie": ["materialesh zyre", "letrash zyre"],
    "sigurisë": ["vrojtimit", "sigurimit fizik"],
    "ngrohjes": ["kaldajës", "ngrohjes qendrore"],
    "zemrës": ["zemre"],
    "gjakut": ["gjaku"],
}
ABBREVIATIONS: dict[str, str] = {
    "materialesh": "mat.",
    "materiale": "mat.",
    "laboratorike": "lab.",
    "laboratorikë": "lab.",
    "laboratorin": "lab.",
    "mjekësore": "mjek.",
    "pajisjesh": "pajis.",
    "shërbimi": "shërb.",
    "shërbim": "shërb.",
    "mirëmbajtje": "mirëmb.",
    "kirurgjikale": "kirurg.",
    "elektrodash": "elektr.",
    "furnizim": "furn.",
    "instrumentesh": "instr.",
    "për": "p/",
}
PREFIXES = ["Loti 1: ", "Loti 2: ", "LOT 3 - ", "Rishpallje: ", "Procedurë e përsëritur - "]
SUFFIXES = [
    " - rishpallje",
    " (procedurë e përsëritur)",
    " për 12 muaj",
    " sipas specifikimeve teknike",
    " (marrëveshje kuadër)",
]
_WORD = re.compile(r"[^\W\d_][\w\-ëçËÇ]*", re.UNICODE)


def _match_case(src: str, repl: str) -> str:
    return repl[:1].upper() + repl[1:] if src[:1].isupper() else repl


def _replace_words(title: str, table: dict, rng: random.Random, p: float) -> str:
    def sub(m: re.Match) -> str:
        w = m.group(0)
        options = table.get(w.lower())
        if not options or rng.random() >= p:
            return w
        repl = options if isinstance(options, str) else rng.choice(options)
        return _match_case(w, repl)

    return _WORD.sub(sub, title)


def _reorder(title: str, rng: random.Random) -> str:
    """Move a "për …" purpose clause to the front, or swap the two parts of an "X dhe Y"."""
    if " për " in title and rng.random() < 0.5:
        head, tail = title.split(" për ", 1)
        return f"Për {tail}: {head[:1].lower()}{head[1:]}"
    if " dhe " in title:
        left, right = title.split(" dhe ", 1)
        words = left.split(" ")
        if len(words) >= 2:
            return " ".join([*words[:-1], right]) + " dhe " + words[-1]
    return title


def _typo(title: str, rng: random.Random) -> str:
    words = [m for m in _WORD.finditer(title) if len(m.group(0)) >= 5]
    if not words:
        return title
    m = rng.choice(words)
    w = m.group(0)
    i = rng.randrange(1, len(w) - 1)
    op = rng.choice(["drop", "swap", "double"])
    if op == "drop":
        w2 = w[:i] + w[i + 1 :]
    elif op == "swap":
        w2 = w[: i - 1] + w[i] + w[i - 1] + w[i + 1 :]
    else:
        w2 = w[:i] + w[i] + w[i:]
    return title[: m.start()] + w2 + title[m.end() :]


def _strip_diacritics(title: str) -> str:
    return title.replace("ë", "e").replace("Ë", "E").replace("ç", "c").replace("Ç", "C")


def _clean_spaces(title: str) -> str:
    return re.sub(r"\s+", " ", title).strip()


def vary(template: str, rng: random.Random, year: int | None = None) -> str:
    """One varied rendering of a template. Each step is independent and random."""
    t = template
    if rng.random() < 0.5:
        t = _replace_words(t, SYNONYMS, rng, 0.6)
    if rng.random() < 0.3:
        t = _replace_words(t, ABBREVIATIONS, rng, 0.5)
    if rng.random() < 0.3:
        t = _reorder(t, rng)
    if rng.random() < 0.15:
        t = rng.choice(PREFIXES) + t
    if rng.random() < 0.15:
        t = t + rng.choice(SUFFIXES)
    if year is not None and rng.random() < 0.35:
        t = f"{t} për vitin {year}"
    for _ in range(sum(rng.random() < 0.3 for _ in range(2))):  # 0, 1 or 2 typos
        t = _typo(t, rng)
    if rng.random() < 0.35:
        t = _strip_diacritics(t)
    r = rng.random()
    if r < 0.1:
        t = t.upper()
    elif r < 0.2:
        t = t.lower()
    return _clean_spaces(t)


_BLOCKED_TOKENS: set[str] | None = None


def _has_real_token(title: str) -> bool:
    """True if a token is a real place/institution name (a typo could produce one)."""
    global _BLOCKED_TOKENS
    if _BLOCKED_TOKENS is None:
        _BLOCKED_TOKENS = {b for b in load_blocklist() if " " not in b and len(b) >= 4}
    return any(tok in _BLOCKED_TOKENS for tok in normalize(title).split())


def safe_vary(template: str, rng: random.Random, year: int | None = None) -> str:
    """``vary``, redrawn until no token is a real place name (the template itself never is)."""
    for _ in range(50):
        t = vary(template, rng, year)
        if not _has_real_token(t):
            return t
    return template


# ------------------------------------------------------------ held-out templates


def template_id(subsector: str, index: int) -> str:
    return f"{subsector}:{index:02d}"


def split_templates(
    seed: str = HOLDOUT_SEED, share: float = HOLDOUT_SHARE
) -> dict[str, dict[str, list[int]]]:
    """Per subsector, the template indices used for training and those held out for testing.

    Seeded and public: the point is that the test phrasings are never seen in training,
    not that nobody knows which they are. At least two templates per subsector are held out.
    """
    out = {}
    for s in SUBSECTORS:
        idx = list(range(len(TEMPLATES[s])))
        rng = random.Random(hashlib.sha256(f"{seed}:{s}".encode()).hexdigest())
        rng.shuffle(idx)
        k = max(2, round(share * len(idx)))
        out[s] = {"test": sorted(idx[:k]), "train": sorted(idx[k:])}
    return out


def build_corpus(
    seed: str = CORPUS_SEED,
    per_template: int = 40,
    generic_share: float = GENERIC_SHARE,
    holdout_seed: str = HOLDOUT_SEED,
    per_template_seen: int = 10,
) -> dict:
    """A labelled title corpus: per template ``per_template`` varied titles.

    Every record has the varied ``title``, the unvaried ``clean`` template text, the true
    ``subsector``, the ``template`` id, whether the template is ``original`` (from the
    v1–v3 generator) and its ``split`` ("train" or "test", by held-out template). Generic
    titles ("Blerje materialesh mjekësore") are added for the medical subsectors at
    ``generic_share``, labelled with the subsector they were bought for and split at
    random: no title can reveal their subsector, so they cap any classifier's accuracy.

    A third split, "seen", holds ``per_template_seen`` fresh variations of each *training*
    template (own random stream, so train and test are unchanged). It is never trained on:
    it measures the old, circular kind of test, known templates in new surface forms.
    """
    rng = random.Random(hashlib.sha256(seed.encode()).hexdigest())
    split = split_templates(holdout_seed)
    records = []
    for s in SUBSECTORS:
        n_orig = len(ORIGINAL[s])
        for i, template in enumerate(TEMPLATES[s]):
            part = "test" if i in split[s]["test"] else "train"
            for _ in range(per_template):
                year = rng.randint(2013, 2025)
                records.append(
                    {
                        "title": safe_vary(template, rng, year),
                        "clean": template,
                        "subsector": s,
                        "template": template_id(s, i),
                        "original": i < n_orig,
                        "generic": False,
                        "split": part,
                    }
                )
        if s == "tjeter":
            continue
        n_generic = round(generic_share * per_template * len(TEMPLATES[s]) / (1 - generic_share))
        for _ in range(n_generic):
            g = rng.randrange(len(GENERIC))
            records.append(
                {
                    "title": safe_vary(GENERIC[g], rng, rng.randint(2013, 2025)),
                    "clean": GENERIC[g],
                    "subsector": s,
                    "template": f"generic:{g:02d}",
                    "original": True,
                    "generic": True,
                    "split": "test" if rng.random() < HOLDOUT_SHARE else "train",
                }
            )
    srng = random.Random(hashlib.sha256(f"{seed}:seen".encode()).hexdigest())
    for s in SUBSECTORS:
        n_orig = len(ORIGINAL[s])
        for i in split[s]["train"]:
            for _ in range(per_template_seen):
                records.append(
                    {
                        "title": safe_vary(TEMPLATES[s][i], srng, srng.randint(2013, 2025)),
                        "clean": TEMPLATES[s][i],
                        "subsector": s,
                        "template": template_id(s, i),
                        "original": i < n_orig,
                        "generic": False,
                        "split": "seen",
                    }
                )
    meta = {
        "generator": "synthetic.titles",
        "seed": seed,
        "holdout_seed": holdout_seed,
        "per_template": per_template,
        "generic_share": generic_share,
        "templates": {s: len(TEMPLATES[s]) for s in SUBSECTORS},
        "held_out_templates": {
            s: [template_id(s, i) for i in split[s]["test"]] for s in SUBSECTORS
        },
        "counts": dict(Counter(r["split"] for r in records)),
        "notice": "Tituj sintetikë; etiketat vijnë nga shablloni, jo nga një çelës përgjigjesh.",
    }
    return {"meta": meta, "records": records}


# ---------------------------------------------------------------- generator hook


def vary_dataset_titles(tenders: list[dict], anomalies: list[dict], rng: random.Random) -> None:
    """Re-draw every tender's title from ``TEMPLATES`` and vary it (generator flag).

    Needs the generator's private ``_subsector`` and ``_year`` fields, so it runs inside
    the generator before they are removed. Tenders of one planted split purchase keep one
    shared title, as in the generator. Uses its own random generator, so nothing but the
    titles changes.
    """
    group: dict[str, str] = {}
    for a in anomalies:
        if a["type"] == "split_purchase":
            for k in a["tenders"]:
                group[k] = a["id"]
    shared: dict[str, str] = {}
    for t in tenders:
        g = group.get(t["key"])
        if g is not None and g in shared:
            t["title"] = shared[g]
            continue
        sub = t["_subsector"]
        if sub != "tjeter" and rng.random() < GENERIC_SHARE:
            template = rng.choice(GENERIC)
        else:
            template = rng.choice(TEMPLATES[sub])
        t["title"] = safe_vary(template, rng, t["_year"])
        if g is not None:
            shared[g] = t["title"]


def main() -> None:
    ap = argparse.ArgumentParser(description="Write the labelled title corpus (public seed).")
    ap.add_argument("--out", default="data/synthetic/title_corpus.json")
    ap.add_argument("--per-template", type=int, default=40)
    args = ap.parse_args()
    corpus = build_corpus(per_template=args.per_template)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(corpus, ensure_ascii=False, indent=1), encoding="utf-8")
    c = corpus["meta"]["counts"]
    print(f"title corpus: {out} ({c.get('train', 0)} train, {c.get('test', 0)} test titles)")


if __name__ == "__main__":
    main()

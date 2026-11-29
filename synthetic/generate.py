"""Generate Hëna's synthetic health-procurement dataset.

Reads ONLY synthetic/calibration.json (aggregate statistics) and invents everything
else: institutions, companies, tenders, bids and appeals. Real records are never
read or copied.

Anomalies are planted at random positions chosen by a secret seed (HENA_SYNTH_SEED).
Their answer key is written to a separate file (default data/benchmark/), which the
backend never mounts and the scoring code never reads.

    python -m synthetic.generate --out data/synthetic/dataset_v2.json \
                                 --answer-key data/benchmark/answer_key_v2.json

v2 adds anonymous company owners ("P-0047") and the "fake competition" anomaly
(plant_ownership). ``--no-ownership`` reproduces the v1 generator for the same seed.
``--title-variation`` (off by default, so v1–v3 stay reproducible) re-draws every title
from the larger template set in synthetic/titles.py and varies it (synonyms,
abbreviations, word order, typos); only the titles change.

Calibration targets and deliberate deviations are documented in docs/synthetic-data.md.
"""

import argparse
import bisect
import hashlib
import json
import math
import os
import random
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from synthetic.names import NameFactory
from synthetic.titles import vary_dataset_titles

CALIBRATION = Path(__file__).with_name("calibration.json")

# Albanian small-value threshold used for split-purchase anomalies (assumption, see docs).
SMALL_VALUE_THRESHOLD = 800_000
# Minimum share of each medical subsector among medical tenders (deviation, see docs).
MIN_MEDICAL_SUBSECTOR_SHARE = 0.04

SUBSECTORS = [
    "imazheria",
    "laboratori",
    "pediatria",
    "onkologjia",
    "kardiologjia",
    "anestezi_reanimacion",
    "kirurgjia_sallat",
    "ilacet_pergjithshme",
    "tjeter",
]

PROCEDURES = {  # national procedure (calibration key) -> (internal code, Albanian label)
    "Small Value": ("small_value", "Prokurim me vlerë të vogël"),
    "Open Local": ("open", "Procedurë e hapur"),
    "Open INT": ("open_international", "Procedurë e hapur ndërkombëtare"),
    "Open Simple": ("open_simplified", "Procedurë e thjeshtuar e hapur"),
    "Request for Proposals": ("request_for_proposals", "Kërkesë për propozime"),
    "Negotiated without Notice": ("negotiated_without_notice", "Procedurë me negocim pa shpallje"),
    "Purchase Tickets": ("tickets", "Blerje biletash"),
}
SUPPLY = {"SUPPLIES": "Mallra", "SERVICES": "Shërbime", "WORKS": "Punë"}
DECISIONS = {
    "VP": "VP - Vendim Përfundimtar",
    "VD-P": "VD-P - Vendim Deklarativ/AK ka pranuar plotësisht ankesën",
    "VD": "VD - Vendim Deklarativ/AK pranon pjesërisht ankesën",
}

TITLES = {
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
GENERIC_TITLES = [
    "Blerje materialesh mjekësore",
    "Blerje pajisjesh mjekësore",
    "Blerje mallrash për nevojat e institucionit",
]
CPV = {  # real CPV vocabulary codes (public classification), one list per subsector
    "imazheria": ["33111000-1", "33112000-8", "33696800-7"],
    "laboratori": ["33696500-0", "38434000-6", "33793000-5"],
    "pediatria": ["33192000-2", "15882000-7"],
    "onkologjia": ["33652000-5", "33151000-3"],
    "kardiologjia": ["33182000-9", "33123000-8"],
    "anestezi_reanimacion": ["33172000-6", "24111900-4", "33157000-5"],
    "kirurgjia_sallat": ["33162000-3", "33169000-2", "33141000-0", "33183000-6"],
    "ilacet_pergjithshme": ["33600000-6", "33690000-3", "33620000-2"],
    "tjeter": ["09134000-7", "90910000-9", "15800000-6", "50700000-2", "79713000-5", "30192000-1"],
}


# ------------------------------------------------------------------ sampling helpers


class Dist:
    """Inverse-CDF sampling from calibration quantiles (log-linear between points)."""

    def __init__(self, quantiles: dict[str, float], lo: float, hi: float):
        pts = sorted((int(k[1:]) / 100, max(v, lo)) for k, v in quantiles.items())
        self.p = [0.0] + [p for p, _ in pts] + [1.0]
        first, last = pts[0][1], pts[-1][1]
        self.v = [max(lo, first / 2)] + [v for _, v in pts] + [min(hi, last * 2)]
        self.log = all(v > 0 for v in self.v)

    def sample(self, rng: random.Random) -> float:
        u = rng.random()
        i = min(bisect.bisect_right(self.p, u), len(self.p) - 1)
        p0, p1, v0, v1 = self.p[i - 1], self.p[i], self.v[i - 1], self.v[i]
        t = 0.0 if p1 == p0 else (u - p0) / (p1 - p0)
        if self.log:
            return math.exp(math.log(v0) + t * (math.log(v1) - math.log(v0)))
        return v0 + t * (v1 - v0)


def weighted(rng: random.Random, shares: dict[str, float]) -> str:
    keys = list(shares)
    return rng.choices(keys, weights=[shares[k] for k in keys])[0]


def lognormal_weights(rng: random.Random, n: int, sigma: float) -> list[float]:
    return [rng.lognormvariate(0, sigma) for _ in range(n)]


def round_lek(x: float) -> int:
    return int(round(x / 100.0) * 100)


# ------------------------------------------------------------------------ model


@dataclass
class World:
    rng: random.Random
    cal: dict
    names: NameFactory
    institutions: list[dict] = field(default_factory=list)
    companies: list[dict] = field(default_factory=list)
    tenders: list[dict] = field(default_factory=list)
    appeals: list[dict] = field(default_factory=list)
    anomalies: list[dict] = field(default_factory=list)
    market: dict[str, list[dict]] = field(default_factory=dict)
    favorite: dict[tuple[str, str], dict] = field(default_factory=dict)


def subsector_shares(cal: dict) -> dict[str, float]:
    real = cal["mendeley"]["subsector_shares_cpv_coded"]
    other = real.get("tjeter", 0.74)
    medical = [s for s in SUBSECTORS if s != "tjeter"]
    raw = {s: max(real.get(s, 0.0), 0.0) for s in medical}
    total = sum(raw.values()) or 1.0
    shares = {s: max(raw[s] / total, MIN_MEDICAL_SUBSECTOR_SHARE) for s in medical}
    norm = sum(shares.values())
    out = {s: (1 - other) * v / norm for s, v in shares.items()}
    out["tjeter"] = other
    return out


def build_institutions(w: World, n: int) -> None:
    health_share = w.cal["mendeley"]["health_buyer_share"]
    sizes = lognormal_weights(w.rng, n, 1.4)
    for i in range(n):
        place = w.names.place()
        if i < 2:
            kind, name = "university_hospital", f"Qendra Spitalore Universitare {place}"
        elif w.rng.random() < health_share:
            kind, name = w.rng.choice(
                [
                    ("regional_hospital", f"Spitali Rajonal {place}"),
                    ("regional_hospital", f"Spitali Rajonal {place}"),
                    ("municipal_hospital", f"Spitali Bashkiak {place}"),
                    ("health_centre", f"Qendra Shëndetësore {place}"),
                    ("health_operator", f"Njësia Vendore e Kujdesit Shëndetësor {place}"),
                    ("maternity", f"Maternitet {place}"),
                ]
            )
        else:
            kind, name = "municipality", f"Bashkia {place}"
        w.institutions.append(
            {
                "key": f"SIN-I-{i + 1:04d}",
                "name": name,
                "kind": kind,
                "city": place,
                "_weight": sizes[i] * (6 if kind == "university_hospital" else 1),
            }
        )


def build_companies(w: World, n: int, shares: dict[str, float]) -> None:
    for i in range(n):
        primary = weighted(w.rng, shares)
        c = {
            "key": f"SIN-C-{i + 1:04d}",
            "name": w.names.company(primary),
            "nipt": w.names.nipt(),
            "subsectors": [primary],
            "_weight": w.rng.lognormvariate(0, 1.6),
        }
        if w.rng.random() < 0.3:
            c["subsectors"].append(w.rng.choice(SUBSECTORS))
        w.companies.append(c)
    for s in SUBSECTORS:
        w.market[s] = [c for c in w.companies if s in c["subsectors"]] or w.companies[:5]


def pick_companies(w: World, subsector: str, k: int, buyer: dict) -> list[dict]:
    pool = w.market[subsector]
    k = min(k, len(pool))
    chosen: list[dict] = []
    fav = w.favorite.get((buyer["key"], subsector))
    if fav is not None and w.rng.random() < 0.28:
        chosen.append(fav)
    weights = [c["_weight"] for c in pool]
    while len(chosen) < k:
        c = w.rng.choices(pool, weights=weights)[0]
        if c not in chosen:
            chosen.append(c)
    return chosen


FALLBACK = {  # used only if a calibration cell was suppressed (< MIN_CELL tenders)
    "deadline_days": {"p05": 1, "p50": 10, "p95": 40},
    "winning_bid_all": {"p05": 20_000, "p50": 300_000, "p95": 20_000_000},
    "bid_to_estimate_ratio": {"p05": 0.5, "p50": 0.92, "p95": 1.0},
    "bids_per_lot": {"1": 0.3, "2": 0.25, "3": 0.2, "4": 0.15, "5": 0.1},
    "supply_mix": {"SUPPLIES": 0.6, "SERVICES": 0.3, "WORKS": 0.1},
}


def make_tender(w: World, idx: int, year: int, buyer: dict, subsector: str, proc: str) -> dict:
    rng = w.rng
    cal = {k: (w.cal["mendeley"]["procedures"][proc].get(k) or v) for k, v in FALLBACK.items()}
    code, label = PROCEDURES[proc]
    start = date(year, 1, 1)
    announced = start + timedelta(days=rng.randrange(0, 365 if year % 4 else 366))
    days = max(0, round(Dist(cal["deadline_days"], 0, 120).sample(rng)))
    deadline = datetime.combine(announced + timedelta(days=days), datetime.min.time()).replace(
        hour=rng.choice([10, 11, 12, 14])
    )
    n_bids = int(weighted(rng, cal["bids_per_lot"]))
    win_value = Dist(cal["winning_bid_all"], 5_000, 2_000_000_000).sample(rng)
    ratio = min(max(Dist(cal["bid_to_estimate_ratio"], 0.2, 1.0).sample(rng), 0.2), 1.0)
    ceiling = round_lek(win_value / ratio)
    win_value = min(round_lek(win_value), ceiling)
    bidders = pick_companies(w, subsector, n_bids, buyer)
    winner = bidders[0] if w.rng.random() < 0.5 else rng.choice(bidders)
    bids = []
    for c in bidders:
        value = win_value if c is winner else round_lek(win_value * rng.uniform(1.01, 1.35))
        bids.append(
            {
                "company": c["key"],
                "value": value,
                "is_winner": c is winner,
                "is_disqualified": False,
            }
        )
    bids.sort(key=lambda b: b["value"])
    for r, b in enumerate(bids, 1):
        b["rank"] = r
    title = (
        rng.choice(GENERIC_TITLES)
        if (subsector != "tjeter" and rng.random() < 0.08)
        else rng.choice(TITLES[subsector])
    )
    awarded = deadline.date() + timedelta(days=rng.randint(5, 40))
    return {
        "key": f"SIN-T-{idx:06d}",
        "reference": f"SIN-REF-{year}-{idx:06d}",
        "title": f"{title} për vitin {year}" if rng.random() < 0.35 else title,
        "institution": buyer["key"],
        "procedure_type": code,
        "procedure_type_raw": label,
        "contract_type": SUPPLY[weighted(rng, cal["supply_mix"])],
        "status": "Fitues i shpallur",
        "ceiling": ceiling,
        "winning_bid": win_value,
        "num_bidders": len(bids),
        "winner": winner["key"],
        "announced_on": announced.isoformat(),
        "deadline": deadline.isoformat(),
        "awarded_on": awarded.isoformat(),
        "signed_on": (awarded + timedelta(days=rng.randint(5, 25))).isoformat(),
        "cpv": rng.choice(CPV[subsector])
        if rng.random() < w.cal["mendeley"]["cpv_coded_share"]
        else None,
        "bids": bids,
        "_subsector": subsector,
        "_year": year,
        "_proc": proc,
    }


def set_winner(t: dict, company: dict, value: int | None = None) -> None:
    """Make `company` the winning bidder of tender t (adding it as a bidder if needed)."""
    value = value if value is not None else t["winning_bid"]
    if not any(b["company"] == company["key"] for b in t["bids"]):
        if len(t["bids"]) >= 1:
            t["bids"].pop()  # keep the bid count
        t["bids"].append(
            {"company": company["key"], "value": value, "is_winner": True, "is_disqualified": False}
        )
    for b in t["bids"]:
        b["is_winner"] = b["company"] == company["key"]
        if b["is_winner"]:
            b["value"] = value
        elif b["value"] <= value:
            b["value"] = round_lek(value * 1.05)
    t["bids"].sort(key=lambda b: b["value"])
    for r, b in enumerate(t["bids"], 1):
        b["rank"] = r
    t["winner"], t["winning_bid"], t["num_bidders"] = company["key"], value, len(t["bids"])


# --------------------------------------------------------------------- anomalies


def plant_anomalies(w: World) -> None:
    rng = w.rng
    by_buyer_sub: dict[tuple, list[dict]] = defaultdict(list)
    for t in w.tenders:
        by_buyer_sub[(t["institution"], t["_subsector"])].append(t)
    taken: set[str] = set()

    def record(kind: str, tenders: list[dict], **params) -> None:
        w.anomalies.append(
            {
                "id": f"A{len(w.anomalies) + 1:03d}",
                "type": kind,
                "tenders": [t["key"] for t in tenders],
                **params,
            }
        )
        taken.update(t["key"] for t in tenders)

    # 1. Rigged single bid: open procedure, one bidder, bid ~99% of ceiling, short deadline.
    open_procs = {"Open Local", "Open Simple", "Request for Proposals", "Open INT"}
    cands = [t for t in w.tenders if t["_proc"] in open_procs]
    for t in rng.sample(cands, min(len(cands), max(10, len(w.tenders) // 110))):
        winner = next(c for c in w.companies if c["key"] == t["winner"])
        t["bids"] = [b for b in t["bids"] if b["company"] == winner["key"]]
        t["ceiling"] = round_lek(t["winning_bid"] / rng.uniform(0.985, 0.999))
        ann = date.fromisoformat(t["announced_on"])
        t["deadline"] = (
            datetime.combine(ann + timedelta(days=rng.randint(2, 4)), datetime.min.time())
            .replace(hour=10)
            .isoformat()
        )
        set_winner(t, winner)
        record("rigged_single_bid", [t], company=winner["key"])

    # 2. Repeat winner: one company wins most of a buyer's tenders in a subsector.
    groups = [g for (_, sub), g in by_buyer_sub.items() if sub != "tjeter" and 8 <= len(g) <= 60]
    for g in rng.sample(groups, min(len(groups), 6)):
        company = rng.choice(w.market[g[0]["_subsector"]])
        span = sorted(g, key=lambda t: t["announced_on"])
        chosen = [t for t in span if t["key"] not in taken and rng.random() < 0.8][:25]
        for t in chosen:
            set_winner(t, company)
        if chosen:
            record("repeat_winner", chosen, company=company["key"], institution=g[0]["institution"])

    # 3. Split purchases: a burst of Small Value tenders just under the threshold.
    for _ in range(max(6, len(w.tenders) // 350)):
        buyer = rng.choice([i for i in w.institutions if i["kind"] != "municipality"])
        sub = rng.choice([s for s in SUBSECTORS if s != "tjeter"])
        company = rng.choice(w.market[sub])
        year = rng.choice(range(2015, 2026))
        start = date(year, rng.randint(1, 11), rng.randint(1, 28))
        series = []
        for _k in range(rng.randint(3, 6)):
            t = make_tender(w, len(w.tenders) + 1, year, buyer, sub, "Small Value")
            ann = start + timedelta(days=rng.randint(0, 21))
            t["announced_on"] = ann.isoformat()
            t["deadline"] = (
                datetime.combine(ann + timedelta(days=1), datetime.min.time())
                .replace(hour=12)
                .isoformat()
            )
            value = round_lek(SMALL_VALUE_THRESHOLD * rng.uniform(0.86, 0.99))
            t["ceiling"] = round_lek(value / rng.uniform(0.95, 0.995))
            t["title"] = series[0]["title"] if series else t["title"]
            t["cpv"] = series[0]["cpv"] if series else (t["cpv"] or rng.choice(CPV[sub]))
            set_winner(t, company, value)
            w.tenders.append(t)
            series.append(t)
        record(
            "split_purchase",
            series,
            company=company["key"],
            institution=buyer["key"],
            threshold=SMALL_VALUE_THRESHOLD,
        )

    # 4. Bid rotation: a closed group always bids together and takes turns winning.
    for _ in range(3):
        sub = rng.choice([s for s in SUBSECTORS if s != "tjeter"])
        pool = [c for c in w.market[sub]]
        if len(pool) < 4:
            continue
        cartel = rng.sample(pool, rng.randint(3, 4))
        buyers = rng.sample(w.institutions, 2)
        targets = [
            t
            for t in w.tenders
            if t["institution"] in {b["key"] for b in buyers}
            and t["key"] not in taken
            and t["_proc"] != "Small Value"
        ]
        chosen = sorted(
            rng.sample(targets, min(len(targets), rng.randint(8, 12))),
            key=lambda t: t["announced_on"],
        )
        for n, t in enumerate(chosen):
            winner = cartel[n % len(cartel)]
            value = t["winning_bid"]
            t["bids"] = [
                {
                    "company": c["key"],
                    "value": value if c is winner else round_lek(value * rng.uniform(1.03, 1.08)),
                    "is_winner": c is winner,
                    "is_disqualified": False,
                }
                for c in cartel
            ]
            t["ceiling"] = round_lek(value / rng.uniform(0.97, 0.995))
            set_winner(t, winner, value)
        if chosen:
            record("bid_rotation", chosen, companies=[c["key"] for c in cartel])

    # 5. Negotiated without notice used repeatedly for one supplier at high values.
    nwn = w.cal["mendeley"]["procedures"]["Negotiated without Notice"]
    high = Dist(nwn["winning_bid_all"], 5_000, 2_000_000_000)
    for _ in range(4):
        buyer = rng.choice([i for i in w.institutions if i["kind"] != "municipality"])
        sub = rng.choice(SUBSECTORS)
        company = rng.choice(w.market[sub])
        year = rng.choice(range(2014, 2026))
        series = []
        for _k in range(rng.randint(4, 6)):
            t = make_tender(w, len(w.tenders) + 1, year, buyer, sub, "Negotiated without Notice")
            value = round_lek(max(high.sample(rng) for _ in range(6)))  # upper tail
            t["ceiling"] = round_lek(value / rng.uniform(0.97, 1.0))
            set_winner(t, company, value)
            w.tenders.append(t)
            series.append(t)
        record("negotiated_abuse", series, company=company["key"], institution=buyer["key"])

    # 6. Upheld appeal, yet the same company keeps the award.
    cands = [
        t
        for t in w.tenders
        if t["num_bidders"] >= 2 and t["key"] not in taken and t["_proc"] != "Small Value"
    ]
    for t in rng.sample(cands, min(len(cands), 10)):
        loser = next(b for b in t["bids"] if not b["is_winner"])
        filed = datetime.fromisoformat(t["deadline"]).date() + timedelta(days=rng.randint(3, 10))
        decided = filed + timedelta(days=rng.randint(15, 40))
        t["awarded_on"] = (decided + timedelta(days=rng.randint(3, 15))).isoformat()
        t["signed_on"] = (date.fromisoformat(t["awarded_on"]) + timedelta(days=7)).isoformat()
        t["_appeal"] = {
            "complainant": loser["company"],
            "filed": filed,
            "decided": decided,
            "code": "VD-P",
        }
        record("upheld_appeal_same_winner", [t], company=t["winner"])


# --------------------------------------------------------------------- ownership
#
# There are no real ownership statistics to calibrate against, so every number below is
# an assumption (documented in docs/synthetic-data.md). Owners are anonymous codes
# ("P-0047"): never a name, real or invented.

OWNERS_PER_COMPANY = {1: 0.62, 2: 0.30, 3: 0.08}  # "most companies have 1–2 owners"
MAX_OWNERS = 3
HOLDING_COMPANY_SHARE = 0.10  # share of companies in a legitimate holding group
HOLDING_GROUP_SIZES = {2: 0.6, 3: 0.3, 4: 0.1}
FAKE_COMPETITION_PAIRS_PER_COMPANY = 1 / 50  # ~7 planted pairs for 365 companies
FAKE_COMPETITION_TENDERS = (2, 5)  # planted tenders per pair
FAKE_COMPETITION_MARKUP = (1.02, 1.10)  # cover bid this much above the winning bid


def plant_ownership(w: World, rng: random.Random) -> None:
    """Give every company anonymous owners, form legitimate holding groups, and plant the
    "fake competition" anomaly: a winner's sister company (shared owner) submits a cover
    bid against it.

    Uses its own random generator, so everything generated before (tenders, bids, the
    other anomalies) is identical with or without ownership. Legitimate holding members
    are chosen among companies that never bid in the same tender, so outside the planted
    tenders, companies with a shared owner never compete with each other.
    """
    by_key = {c["key"]: c for c in w.companies}
    met: dict[str, set[str]] = defaultdict(set)
    for t in w.tenders:
        keys = [b["company"] for b in t["bids"]]
        for k in keys:
            met[k].update(x for x in keys if x != k)
    planted = {k for a in w.anomalies for k in a["tenders"]}
    planted_winners = {t["winner"] for t in w.tenders if t["key"] in planted}

    next_owner = iter(range(1, 1_000_000))
    owners: dict[str, list[int]] = {}
    for c in w.companies:
        n = int(weighted(rng, {str(k): v for k, v in OWNERS_PER_COMPANY.items()}))
        owners[c["key"]] = [next(next_owner) for _ in range(n)]

    shared: set[int] = set()

    def share_owner(group: list[str]) -> None:
        common = next(next_owner)
        shared.add(common)
        for k in group:
            own = owners[k]
            if len(own) >= MAX_OWNERS:  # drop an individual owner, never a shared one
                own.remove(rng.choice([o for o in own if o not in shared] or own))
            own.append(common)

    def compatible(k: str, group: list[str]) -> bool:
        return all(k not in met[g] for g in group)

    # Legitimate holding groups.
    grouped: set[str] = set()
    order = [c["key"] for c in w.companies]
    rng.shuffle(order)
    target = round(HOLDING_COMPANY_SHARE * len(order))
    for start in order:
        if len(grouped) >= target:
            break
        if start in grouped:
            continue
        size = int(weighted(rng, {str(k): v for k, v in HOLDING_GROUP_SIZES.items()}))
        group = [start]
        for k in rng.sample(order, len(order)):
            if len(group) >= size:
                break
            if k not in grouped and k not in group and compatible(k, group):
                group.append(k)
        if len(group) >= 2:
            share_owner(group)
            grouped.update(group)

    # Planted anomaly: fake competition between companies with a shared owner.
    wins: dict[str, list[dict]] = defaultdict(list)
    for t in w.tenders:
        if t["key"] not in planted:
            wins[t["winner"]].append(t)
    used: set[str] = set(planted)
    n_pairs = max(3, round(len(w.companies) * FAKE_COMPETITION_PAIRS_PER_COMPANY))
    winners = [k for k, ts in wins.items() if len(ts) >= 3 and k not in planted_winners]
    for wk in rng.sample(winners, len(winners)):
        if n_pairs == 0:
            break
        subs = by_key[wk]["subsectors"]
        sisters = [
            c["key"]
            for c in w.companies
            if c["key"] != wk
            and c["key"] not in planted_winners
            and c["key"] not in grouped
            and set(c["subsectors"]) & set(subs)
            and compatible(c["key"], [wk])
        ]
        tenders = [t for t in wins[wk] if t["key"] not in used]
        if not sisters or len(tenders) < FAKE_COMPETITION_TENDERS[0]:
            continue
        sk = rng.choice(sisters)
        k = min(len(tenders), rng.randint(*FAKE_COMPETITION_TENDERS))
        chosen = sorted(rng.sample(tenders, k), key=lambda t: t["key"])
        for t in chosen:
            t["bids"].append(
                {
                    "company": sk,
                    "value": round_lek(t["winning_bid"] * rng.uniform(*FAKE_COMPETITION_MARKUP)),
                    "is_winner": False,
                    "is_disqualified": False,
                }
            )
            t["bids"].sort(key=lambda b: (not b["is_winner"], b["value"]))
            for r, b in enumerate(t["bids"], 1):
                b["rank"] = r
            t["num_bidders"] = len(t["bids"])
            used.add(t["key"])
        share_owner([wk, sk])
        grouped.update((wk, sk))
        w.anomalies.append(
            {
                "id": f"A{len(w.anomalies) + 1:03d}",
                "type": "fake_competition",
                "tenders": [t["key"] for t in chosen],
                "companies": [wk, sk],
            }
        )
        n_pairs -= 1

    # Anonymous codes, numbered in random order so a code says nothing about its role.
    ids = sorted({o for own in owners.values() for o in own})
    numbers = rng.sample(range(1, len(ids) + 1), len(ids))
    code = {o: f"P-{n:04d}" for o, n in zip(ids, numbers, strict=True)}
    for c in w.companies:
        c["owners"] = sorted(code[o] for o in owners[c["key"]])


def build_appeals(w: World) -> None:
    rate = w.cal["kpp"]["appeals_per_non_small_value_tender"] or 0.1
    shares = {k: v for k, v in w.cal["kpp"]["decision_code_shares"].items() if k in DECISIONS}
    for t in w.tenders:
        forced = t.pop("_appeal", None)
        if forced is None:
            if t["procedure_type"] == "small_value" or w.rng.random() >= rate:
                continue
            losers = [b for b in t["bids"] if not b["is_winner"]]
            complainant = (
                w.rng.choice(losers)["company"]
                if losers
                else w.rng.choice(w.market[t["_subsector"]])["key"]
            )
            filed = datetime.fromisoformat(t["deadline"]).date() + timedelta(
                days=w.rng.randint(1, 12)
            )
            code = weighted(w.rng, shares)
            forced = {
                "complainant": complainant,
                "filed": filed,
                "code": code,
                "decided": filed + timedelta(days=w.rng.randint(10, 45)),
            }
        n = len(w.appeals) + 1
        w.appeals.append(
            {
                "key": f"SIN-A-{n:05d}",
                "tender": t["key"],
                "institution": t["institution"],
                "complainant": forced["complainant"],
                "complaint_number": f"{n}/{forced['filed'].year}",
                "filed_on": forced["filed"].isoformat(),
                "decided_on": forced["decided"].isoformat(),
                "decision_type": forced["code"],
                "decision_raw": DECISIONS[forced["code"]],
                "upheld": True if forced["code"] in ("VD-P", "VD") else None,
            }
        )


def generate(
    seed: str, scale: float = 0.1, ownership: bool = True, title_variation: bool = False
) -> tuple[dict, dict]:
    """ownership=False reproduces the v1 generator exactly (no owners, no fake competition).

    title_variation=True re-draws and varies the titles (synthetic/titles.py) with its own
    random stream; everything else is identical to title_variation=False.
    """
    cal = json.loads(CALIBRATION.read_text(encoding="utf-8"))
    rng = random.Random(hashlib.sha256(seed.encode()).hexdigest())
    w = World(rng=rng, cal=cal, names=NameFactory(rng))
    m = cal["mendeley"]
    shares = subsector_shares(cal)

    build_institutions(w, max(20, round(m["buyers"]["distinct"] * scale)))
    build_companies(w, max(40, round(m["winners"]["distinct"] * scale * 1.2)), shares)
    for inst in w.institutions:
        for s in SUBSECTORS:
            if rng.random() < 0.5:
                w.favorite[(inst["key"], s)] = rng.choices(
                    w.market[s], weights=[c["_weight"] for c in w.market[s]]
                )[0]

    proc_shares = {p: v["share"] for p, v in m["procedures"].items() if p in PROCEDURES}
    buyer_weights = [i["_weight"] for i in w.institutions]
    idx = 0
    for year_s, count in m["per_year"].items():
        for _ in range(round(count * scale)):
            idx += 1
            buyer = rng.choices(w.institutions, weights=buyer_weights)[0]
            sub = weighted(rng, shares)
            if buyer["kind"] == "municipality" and sub != "tjeter" and rng.random() < 0.5:
                sub = "tjeter"
            w.tenders.append(
                make_tender(w, idx, int(year_s), buyer, sub, weighted(rng, proc_shares))
            )

    plant_anomalies(w)
    if ownership:
        orng = random.Random(hashlib.sha256(f"ownership:{seed}".encode()).hexdigest())
        plant_ownership(w, orng)
    build_appeals(w)
    if title_variation:
        trng = random.Random(hashlib.sha256(f"titles:{seed}".encode()).hexdigest())
        vary_dataset_titles(w.tenders, w.anomalies, trng)

    truth = {t["key"]: t["_subsector"] for t in w.tenders}
    for t in w.tenders:
        for k in ("_subsector", "_year", "_proc"):
            t.pop(k, None)
    institutions = [{k: v for k, v in i.items() if not k.startswith("_")} for i in w.institutions]
    companies = [{k: v for k, v in c.items() if not k.startswith("_")} for c in w.companies]
    fingerprint = hashlib.sha256(f"hena:{seed}".encode()).hexdigest()[:12]
    meta = {
        "generator": "synthetic.generate",
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%d %H:%M"),
        "seed_fingerprint": fingerprint,
        "scale": scale,
        "ownership": ownership,
        "calibration_sha256": hashlib.sha256(CALIBRATION.read_bytes()).hexdigest(),
        "counts": {
            "institutions": len(institutions),
            "companies": len(companies),
            "tenders": len(w.tenders),
            "bids": sum(len(t["bids"]) for t in w.tenders),
            "appeals": len(w.appeals),
        },
        "notice": "Të dhëna sintetike, të modeluara sipas statistikave reale të prokurimeve.",
    }
    if title_variation:
        meta["title_variation"] = True
    dataset = {
        "meta": meta,
        "institutions": institutions,
        "companies": companies,
        "tenders": w.tenders,
        "appeals": w.appeals,
    }
    answer_key = {
        "seed_fingerprint": fingerprint,
        "warning": "Benchmark answer key. Scoring code must never read this file.",
        "anomaly_counts": dict(Counter(a["type"] for a in w.anomalies)),
        "anomalies": w.anomalies,
        "subsector_truth": truth,
    }
    return dataset, answer_key


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default="data/synthetic/dataset_v2.json")
    ap.add_argument("--answer-key", default="data/benchmark/answer_key_v2.json")
    ap.add_argument("--scale", type=float, default=0.1)
    ap.add_argument(
        "--no-ownership",
        action="store_true",
        help="v1 generator: no owners and no fake-competition anomaly",
    )
    ap.add_argument(
        "--title-variation",
        action="store_true",
        help="re-draw and vary titles (synthetic/titles.py); off for v1–v3",
    )
    args = ap.parse_args()
    seed = os.environ.get("HENA_SYNTH_SEED")
    if not seed:
        raise SystemExit(
            "Set HENA_SYNTH_SEED (secret, in .env) so the anomaly positions stay blind."
        )
    out, key = Path(args.out), Path(args.answer_key)
    if out.resolve().parent == key.resolve().parent:
        raise SystemExit("The answer key must not live next to the dataset.")
    dataset, answer_key = generate(
        seed, args.scale, ownership=not args.no_ownership, title_variation=args.title_variation
    )
    for path, obj in ((out, dataset), (key, answer_key)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    c = dataset["meta"]["counts"]
    print(
        f"dataset: {out} ({c['tenders']} tenders, {c['bids']} bids, {c['appeals']} appeals, "
        f"{c['institutions']} institutions, {c['companies']} companies)"
    )
    print(f"answer key: {key} ({len(answer_key['anomalies'])} planted anomaly groups; not printed)")


if __name__ == "__main__":
    main()

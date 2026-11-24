"""Aggregate statistics from real data, used only to calibrate the synthetic dataset.

Reads the locally cached (gitignored) source files and writes AGGREGATES ONLY:
shares, quantiles and counts. No record, name, NIPT or identifier leaves this
function. Any group with fewer than MIN_CELL tenders is suppressed.

Sources (attribution required, see docs/synthetic-data.md):
* Mendeley Data, "Public Procurement, Companies, and Contracting Networks",
  DOI 10.17632/nfhtfwn5nk.2, CC BY-NC-SA 4.0 (Albanian rows originate from app.gov.al)
* Open Contracting Data Registry, publication 134 (Albania PPC/KPP complaints), CC BY 4.0

Usage:  python -m hena_pipeline.calibrate data/raw <output.json>
"""

import csv
import gzip
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from datetime import UTC, date, datetime
from pathlib import Path

from hena_pipeline.clean import normalize_name
from hena_pipeline.health import is_health_buyer

MIN_CELL = 10
YEARS = range(2013, 2026)  # coverage before 2013 is thin in the source
QUANTILES = [0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95]

# CPV prefix -> Hëna subsector code (longest prefix wins). Judgement-based mapping,
# documented in docs/synthetic-data.md. Pediatrics has no CPV; see PEDIATRIC_BUYER.
CPV_SUBSECTOR = {
    "33111": "imazheria",
    "33112": "imazheria",
    "33113": "imazheria",
    "33115": "imazheria",
    "33119": "imazheria",
    "336968": "imazheria",  # X-ray contrast media
    "33696": "laboratori",
    "38434": "laboratori",
    "38437": "laboratori",
    "33793": "laboratori",
    "33124": "laboratori",
    "33141620": "laboratori",
    "33652": "onkologjia",
    "33151": "onkologjia",
    "33182": "kardiologjia",
    "33123": "kardiologjia",
    "33172": "anestezi_reanimacion",
    "33170": "anestezi_reanimacion",
    "33157": "anestezi_reanimacion",
    "33162": "kirurgjia_sallat",
    "33169": "kirurgjia_sallat",
    "33168": "kirurgjia_sallat",
    "33183": "kirurgjia_sallat",
    "33184": "kirurgjia_sallat",
    "33141": "kirurgjia_sallat",
    "336": "ilacet_pergjithshme",
}
PEDIATRIC_BUYER = re.compile(r"pediatr|femij|neonat")


def subsector_for(cpvs: list[str]) -> str | None:
    if not cpvs:
        return None
    code = cpvs[0].replace("-", "")
    for n in range(len(code), 2, -1):
        if code[:n] in CPV_SUBSECTOR:
            return CPV_SUBSECTOR[code[:n]]
    return "tjeter"


def _q(values: list[float]) -> dict[str, float] | None:
    if len(values) < MIN_CELL:
        return None
    qs = statistics.quantiles(sorted(values), n=100, method="inclusive")
    return {f"p{int(q * 100):02d}": round(qs[int(q * 100) - 1], 4) for q in QUANTILES}


def _shares(counter: Counter) -> dict[str, float]:
    total = sum(counter.values())
    return {k: round(v / total, 4) for k, v in counter.most_common() if v >= MIN_CELL}


def _d(s: str) -> date | None:
    try:
        return date.fromisoformat(s[:10])
    except (ValueError, TypeError):
        return None


def _f(s: str) -> float | None:
    try:
        v = float(s)
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None


def mendeley(path: Path) -> dict:
    csv.field_size_limit(10**8)
    tenders: dict[tuple, dict] = {}
    with gzip.open(path, "rt", encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            cpvs = [c.strip() for c in r["tender_cpvs"].split(",") if c.strip()]
            health_buyer = is_health_buyer(r["buyer_name"])
            if not (health_buyer or any(c.startswith("33") for c in cpvs)):
                continue
            year = int(r["tender_year"])
            if year not in YEARS:
                continue
            key = (
                r["buyer_id"],
                r["tender_publications_firstcallfortenderdate"],
                r["tender_biddeadline"],
                r["tender_digiwhist_price_eur"],
                r["tender_nationalproceduretype"],
            )
            t = tenders.setdefault(
                key,
                {
                    "year": year,
                    "buyer": r["buyer_id"],
                    "proc": r["tender_nationalproceduretype"],
                    "supply": r["tender_supplytype"],
                    "cpvs": cpvs,
                    "pediatric": bool(
                        PEDIATRIC_BUYER.search(normalize_name(r["buyer_name"]) or "")
                    ),
                    "health_buyer": health_buyer,
                    "first": _d(r["tender_publications_firstcallfortenderdate"]),
                    "deadline": _d(r["tender_biddeadline"]),
                    "lots": 0,
                    "bids": [],
                    "win": [],
                    "ratio": [],
                    "winners": set(),
                },
            )
            t["lots"] += 1
            if (b := r["lot_bidscount"]).isdigit():
                t["bids"].append(int(b))
            if (p := _f(r["bid_price"])) is not None:
                t["win"].append(p)
            bp, ep = _f(r["bid_price_ppp"]), _f(r["tender_estimatedprice_ppp"])
            if bp and ep:
                t["ratio"].append(bp / ep)
            t["winners"].add(r["bidder_id"])

    ts = list(tenders.values())
    by_proc: dict[str, list[dict]] = defaultdict(list)
    for t in ts:
        by_proc[t["proc"]].append(t)

    per_proc = {}
    for proc, group in by_proc.items():
        if len(group) < MIN_CELL:
            continue
        first_lot_bids = [t["bids"][0] for t in group if t["bids"]]
        per_proc[proc] = {
            "share": round(len(group) / len(ts), 4),
            "single_bid_share": round(sum(b == 1 for b in first_lot_bids) / len(first_lot_bids), 4),
            "bids_per_lot": _shares(Counter(min(b, 12) for b in first_lot_bids)),
            "winning_bid_all": _q([sum(t["win"]) for t in group if t["win"]]),
            "bid_to_estimate_ratio": _q([min(x, 3.0) for t in group for x in t["ratio"][:1]]),
            "deadline_days": _q(
                [
                    (t["deadline"] - t["first"]).days
                    for t in group
                    if t["first"] and t["deadline"] and t["deadline"] >= t["first"]
                ]
            ),
            "supply_mix": _shares(Counter(t["supply"] for t in group)),
            "lots_per_tender": _shares(Counter(min(t["lots"], 5) for t in group)),
        }

    subs = Counter()
    for t in ts:
        if t["pediatric"] and t["health_buyer"]:
            subs["pediatria"] += 1
        elif (s := subsector_for(t["cpvs"])) is not None:
            subs[s] += 1

    buyer_counts = Counter(t["buyer"] for t in ts)
    top_share = []
    by_buyer: dict[str, Counter] = defaultdict(Counter)
    for t in ts:
        for w in t["winners"]:
            by_buyer[t["buyer"]][w] += 1
    for c in by_buyer.values():
        total = sum(c.values())
        if total >= MIN_CELL:
            top_share.append(c.most_common(1)[0][1] / total)
    winner_counts = Counter(w for t in ts for w in t["winners"])

    all_bids = [t["bids"][0] for t in ts if t["bids"]]
    return {
        "tenders": len(ts),
        "per_year": {str(y): c for y, c in sorted(Counter(t["year"] for t in ts).items())},
        "single_bid_share": round(sum(b == 1 for b in all_bids) / len(all_bids), 4),
        "small_value_share": round(len(by_proc.get("Small Value", [])) / len(ts), 4),
        "procedures": per_proc,
        "subsector_shares_cpv_coded": _shares(subs),
        "cpv_coded_share": round(sum(bool(t["cpvs"]) for t in ts) / len(ts), 4),
        "health_buyer_share": round(sum(t["health_buyer"] for t in ts) / len(ts), 4),
        "buyers": {
            "distinct": len(buyer_counts),
            "tenders_per_buyer": _q(list(buyer_counts.values())),
            "top_supplier_share_per_buyer": _q(top_share),
        },
        "winners": {
            "distinct": len(winner_counts),
            "tenders_per_winner": _q(list(winner_counts.values())),
            "top_1pct_share_of_wins": round(
                sum(c for _, c in winner_counts.most_common(max(1, len(winner_counts) // 100)))
                / sum(winner_counts.values()),
                4,
            ),
        },
    }


def kpp(path: Path, mendeley_stats: dict) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        releases = [json.loads(line) for line in fh if line.strip()]
    latest: dict[str, dict] = {}
    for r in releases:
        k = r.get("ocid") or r.get("id")
        if k not in latest or (r.get("date") or "") >= (latest[k].get("date") or ""):
            latest[k] = r
    health = [
        r
        for r in latest.values()
        if is_health_buyer((r["tender"].get("procuringEntity") or {}).get("name"))
    ]
    codes = Counter()
    years = Counter()
    for r in health:
        res = ((r.get("complaints") or {}).get("decision") or {}).get("result") or ""
        codes[res.split(" - ", 1)[0].strip().upper() or "NONE"] += 1
        if (d := _d((r.get("complaints") or {}).get("date") or "")) is not None:
            years[d.year] += 1
    # Appeal rate relative to non-Small-Value health tenders, full KPP years only.
    full_years = [y for y in range(2021, 2026) if years.get(y)]
    per_year = mendeley_stats["per_year"]
    sv = mendeley_stats["small_value_share"]
    denom = sum(per_year.get(str(y), 0) * (1 - sv) for y in full_years)
    return {
        "health_appeals": len(health),
        "per_year": {str(y): c for y, c in sorted(years.items())},
        "appeals_per_non_small_value_tender": round(sum(years[y] for y in full_years) / denom, 4)
        if denom
        else None,
        "decision_code_shares": _shares(codes),
        "upheld_codes": ["VD-P", "VD"],
    }


def main(argv: list[str]) -> None:
    raw, out = Path(argv[0]), Path(argv[1])
    m = mendeley(raw / "mendeley_nfhtfwn5nk" / "AL_pp_sanctions_data.csv.gz")
    k = kpp(raw / "kpp_ocds" / "full.jsonl.gz", m)
    result = {
        "_about": "Aggregate statistics only (no records), used to calibrate "
        "Hëna's synthetic data.",
        "_generated": datetime.now(UTC).strftime("%Y-%m-%d"),
        "_min_cell": MIN_CELL,
        "_health_definition": "CPV starting with 33 OR health-institution buyer "
        "(pipeline/hena_pipeline/health.py)",
        "_sources": [
            {
                "name": "Public Procurement, Companies, and Contracting Networks (Albania file)",
                "doi": "10.17632/nfhtfwn5nk.2",
                "license": "CC BY-NC-SA 4.0",
                "url": "https://doi.org/10.17632/nfhtfwn5nk.2",
            },
            {
                "name": "Albania: Public Procurement Commission (PPC) complaints, OCDS",
                "url": "https://data.open-contracting.org/en/publication/134",
                "license": "CC BY 4.0",
            },
        ],
        "_license": "CC BY-NC-SA 4.0 (adapted from the Mendeley dataset; share-alike)",
        "mendeley": m,
        "kpp": k,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out}: {m['tenders']} health tenders summarised, {k['health_appeals']} appeals")


if __name__ == "__main__":
    main(sys.argv[1:])

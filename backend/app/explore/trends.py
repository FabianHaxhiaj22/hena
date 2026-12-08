"""Institution trends over time: four yearly metrics and the years that stand out.

For each institution and year (by ``announced_on``):

* ``tenders``           number of tenders
* ``single_bid_share``  share of tenders with a single bidder (same as the profile pages)
* ``avg_score``         mean score of its scored tenders, from the app's model (v3 when stored)
* ``top1_share``        that year's biggest supplier's share of the value won, the company
                        graph's definition of ``top1_share`` (``app/graph/concentration.py``)
                        applied to one year: by winning bid, by count if no values

**Unusual year.** A year is marked for a metric when the value is clearly above the
institution's own usual level, judged only from its *earlier* years:

1. The year has at least ``MIN_TENDERS`` tenders. Smaller years are shown greyed out and are
   never marked, and they are not part of anyone's baseline either.
2. Its baseline is every earlier year of the same institution with at least
   ``MIN_TENDERS`` tenders. It needs at least ``MIN_BASELINE_YEARS`` of them.
3. Marked when ``value > mean + max(Z × sd, min_gap)``, with the sample standard
   deviation of the baseline. ``min_gap`` is a per-metric floor, so a flat history
   (sd ≈ 0) can't turn a tiny change into a "jump".

Earlier years only, so a year's mark never depends on what came after it, and adding a new
year of data never changes an old mark.

Read-only: computed on request from the tenders, the stored scores and the winning bids.
Nothing is stored, and the risk model and the graph are not touched. A mark is a reason to
look, not a finding.
"""

from collections import defaultdict
from dataclasses import dataclass
from statistics import fmean, stdev

from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from app.models import Company, Dataset, RiskScore, Tender

MIN_TENDERS = 5
MIN_BASELINE_YEARS = 3
Z = 2.0
RECENT_YEARS = 3

# Same expressions as the profile pages' "by year" (routers/explore.py).
YEAR = func.extract("year", Tender.announced_on)
SINGLE = case((Tender.num_bidders == 1, 1.0), else_=0.0)


@dataclass(frozen=True)
class Metric:
    code: str
    label: str
    # "count", "score" (0–100) or "share" (0–1)
    unit: str
    min_gap: float


METRICS: tuple[Metric, ...] = (
    Metric("tenders", "Numri i tenderëve", "count", 5),
    Metric("single_bid_share", "Me një ofertues", "share", 0.10),
    Metric("avg_score", "Rreziku mesatar", "score", 10.0),
    Metric("top1_share", "Pjesa e furnitorit kryesor", "share", 0.10),
)
METRIC_CODES = tuple(m.code for m in METRICS)


def rule() -> dict:
    """The constants of the rule, for the page's explanation."""
    return {
        "min_tenders": MIN_TENDERS,
        "min_baseline_years": MIN_BASELINE_YEARS,
        "z": Z,
        "recent_years": RECENT_YEARS,
        "metrics": [
            {"code": m.code, "label": m.label, "unit": m.unit, "min_gap": m.min_gap}
            for m in METRICS
        ],
    }


# ------------------------------------------------------------------ the rule


def mark(rows: list[dict]) -> list[dict]:
    """Add ``usual`` (baseline per metric, or None) and ``jumps`` to year rows, in place.

    ``rows`` are one institution's years in order, each with ``tenders`` and the metric
    values (None when there is nothing to measure).
    """
    for row in rows:
        row["enough"] = row["tenders"] >= MIN_TENDERS
    for k, row in enumerate(rows):
        row["usual"] = {}
        row["jumps"] = []
        earlier = [r for r in rows[:k] if r["enough"]]
        for m in METRICS:
            base = [r[m.code] for r in earlier if r[m.code] is not None]
            if len(base) < MIN_BASELINE_YEARS:
                row["usual"][m.code] = None
                continue
            mean, sd = fmean(base), stdev(base)
            threshold = mean + max(Z * sd, m.min_gap)
            row["usual"][m.code] = {
                "mean": mean,
                "sd": sd,
                "threshold": threshold,
                "years": len(base),
            }
            v = row[m.code]
            if row["enough"] and v is not None and v > threshold:
                row["jumps"].append(m.code)
    return rows


def top_share(values: dict[int, float], wins: dict[int, int]) -> tuple[int | None, float | None]:
    """Biggest supplier and its share, as in the company graph: by value, else by count.

    Ties go to more wins, then the lower company id (the graph's sort order).
    """
    if not wins:
        return None, None
    order = sorted(wins, key=lambda c: (-values.get(c, 0.0), -wins[c], c))
    top = order[0]
    total = sum(values.values())
    if total > 0:
        return top, values.get(top, 0.0) / total
    return top, wins[top] / sum(wins.values())


# ------------------------------------------------------------------ data


def year_range(db: Session) -> list[int]:
    """Every year of the dataset, first to last (the same axis for every institution)."""
    lo, hi = db.execute(
        select(func.min(YEAR), func.max(YEAR)).where(
            Tender.dataset == Dataset.demo, Tender.announced_on.is_not(None)
        )
    ).one()
    return [] if lo is None else list(range(int(lo), int(hi) + 1))


def yearly(
    db: Session, version: str | None, institution_id: int | None = None
) -> dict[int, list[dict]]:
    """Institution id → one row per year of the dataset (zeros where it had no tenders),
    marked with :func:`mark`."""
    years = year_range(db)
    where = [
        Tender.dataset == Dataset.demo,
        Tender.announced_on.is_not(None),
        Tender.institution_id.is_not(None),
    ]
    if institution_id is not None:
        where.append(Tender.institution_id == institution_id)
    score_join = and_(RiskScore.tender_id == Tender.id, RiskScore.model_version == version)
    agg = db.execute(
        select(
            Tender.institution_id,
            YEAR,
            func.count(Tender.id),
            func.avg(RiskScore.score),
            func.avg(SINGLE),
        )
        .outerjoin(RiskScore, score_join)
        .where(*where)
        .group_by(Tender.institution_id, YEAR)
    ).all()
    won = db.execute(
        select(
            Tender.institution_id,
            YEAR,
            Tender.winner_company_id,
            func.count(Tender.id),
            func.coalesce(func.sum(Tender.winning_bid), 0),
        )
        .where(*where, Tender.winner_company_id.is_not(None))
        .group_by(Tender.institution_id, YEAR, Tender.winner_company_id)
    ).all()
    values: dict[tuple[int, int], dict[int, float]] = defaultdict(dict)
    wins: dict[tuple[int, int], dict[int, int]] = defaultdict(dict)
    for iid, y, cid, n, v in won:
        values[(iid, int(y))][cid] = float(v)
        wins[(iid, int(y))][cid] = int(n)
    found: dict[int, dict[int, dict]] = defaultdict(dict)
    for iid, y, n, s, sb in agg:
        y = int(y)
        top, share = top_share(values.get((iid, y), {}), wins.get((iid, y), {}))
        found[iid][y] = {
            "year": y,
            "tenders": int(n),
            "avg_score": None if s is None else float(s),
            "single_bid_share": None if sb is None else float(sb),
            "top1_share": share,
            "top1_id": top,
        }
    out = {}
    for iid, by in found.items():
        rows = [
            by.get(y)
            or {
                "year": y,
                "tenders": 0,
                "avg_score": None,
                "single_bid_share": None,
                "top1_share": None,
                "top1_id": None,
            }
            for y in years
        ]
        out[iid] = mark(rows)
    return out


def recent_from(years: list[int]) -> int | None:
    """First year of the "recent" window: the last ``RECENT_YEARS`` years of the data."""
    return years[-1] - RECENT_YEARS + 1 if years else None


def recent_jumps(rows: list[dict], since: int | None) -> list[dict]:
    if since is None:
        return []
    return [
        {"year": r["year"], "metric": m} for r in rows if r["year"] >= since for m in r["jumps"]
    ]


# ------------------------------------------------------------------ API shapes


def _r(v: float | None, n: int) -> float | None:
    return None if v is None else round(v, n)


DIGITS = {"count": 2, "score": 1, "share": 4}


def detail_rows(db: Session, rows: list[dict]) -> list[dict]:
    """Year rows for the institution page, rounded, with the top supplier's name."""
    ids = {r["top1_id"] for r in rows if r["top1_id"] is not None}
    names = (
        dict(db.execute(select(Company.id, Company.name).where(Company.id.in_(ids))).all())
        if ids
        else {}
    )
    out = []
    for r in rows:
        usual = {}
        for m in METRICS:
            u = r["usual"][m.code]
            d = DIGITS[m.unit]
            usual[m.code] = (
                None
                if u is None
                else {
                    "mean": _r(u["mean"], d),
                    "sd": _r(u["sd"], d),
                    "threshold": _r(u["threshold"], d),
                    "years": u["years"],
                }
            )
        out.append(
            {
                "year": r["year"],
                "tenders": r["tenders"],
                "enough": r["enough"],
                "avg_score": _r(r["avg_score"], 1),
                "single_bid_share": _r(r["single_bid_share"], 4),
                "top1_share": _r(r["top1_share"], 4),
                "top1": None
                if r["top1_id"] is None
                else {"id": r["top1_id"], "name": names.get(r["top1_id"])},
                "jumps": r["jumps"],
                "usual": usual,
            }
        )
    return out


def sparkline(rows: list[dict]) -> list[dict]:
    """Average risk per year for the leaderboard's small line."""
    return [
        {
            "year": r["year"],
            "avg_score": _r(r["avg_score"], 1),
            "tenders": r["tenders"],
            "enough": r["enough"],
            "jump": "avg_score" in r["jumps"],
        }
        for r in rows
    ]

"""Re-rank the tenders under other weights and thresholds, from the stored v2 values.

How it stays cheap and honest
-----------------------------
The frozen v2 run stores, per tender, every indicator's observed value and threshold
(``red_flags``) and the two components (``risk_scores``). Each indicator's strength
under a new threshold is recomputed from those stored values with the same formula v2
uses, then combined exactly as v2 does (``app.risk.v2.score.rule_component``, the
noisy-OR) and ranked within the subsector (``app.risk.score.normalize_within``). The
Isolation Forest is never retrained: its stored component is reused, and only its
weight changes. Nothing is written anywhere.

With the v2 settings the result equals the stored v2 scores (tested). Two thresholds
can only be made stricter, because the run does not store what a looser one needs:

* ``bid_rotation``: pairs the graph did not flag are not stored. A tender keeps its
  strongest flagged pair; when that pair's p is above the new limit the tender loses
  the signal (even if a weaker pair of it would still pass: a small undercount).
* ``buyer_concentration``: below the v2 floor the run does not store whether the winner
  is one of the buyer's top suppliers. Above it the result is exact.
"""

from __future__ import annotations

import math
import threading
from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.explore.levels import HIGH, risk_version
from app.explore.search import SUBSECTOR_NAMES
from app.models import Dataset, RedFlag, RiskScore, Tender
from app.risk.score import normalize_within
from app.risk.v2.config import INDICATORS, RiskConfigV2
from app.risk.v2.indicators import LABELS_SQ
from app.risk.v2.score import rule_component

V2 = RiskConfigV2()
TOP_N = 50

# ------------------------------------------------------------------ the knobs


@dataclass(frozen=True)
class Threshold:
    """One indicator's threshold: what the number is, how it compares, its range."""

    default: float
    min: float
    max: float
    step: float
    name: str  # what is compared, in Albanian
    op: str  # "≤", "≥", "<" or ">"
    unit: str  # "count", "percent", "p" or "decimal": how the frontend formats it
    stricter_only: bool = False
    note: str | None = None


_F = V2.flags
THRESHOLDS: dict[str, Threshold] = {
    "single_bidder": Threshold(
        _F.single_bidder_max_bids, 1, 5, 1, "Numri i ofertave", "≤", "count"
    ),
    "high_bid_ratio": Threshold(
        _F.high_bid_ratio, 0.90, 1.00, 0.005, "Oferta fituese / fondi limit", "≥", "percent"
    ),
    "short_deadline": Threshold(
        _F.short_deadline_fraction,
        0.10,
        1.00,
        0.05,
        "Afati / mediana e afatit për atë procedurë",
        "<",
        "percent",
    ),
    "split_purchase": Threshold(
        _F.split_min_count,
        2,
        6,
        1,
        "Blerje me vlerë të vogël, afër pragut, brenda 30 ditëve",
        "≥",
        "count",
    ),
    "upheld_appeal_institution": Threshold(
        _F.appeal_min_upheld,
        1,
        5,
        1,
        "Ankesa të pranuara te institucioni në vitin para",
        "≥",
        "count",
    ),
    "repeat_winner": Threshold(
        V2.repeat_winner.share_floor,
        0.05,
        0.60,
        0.01,
        "Pjesa e fituesit te blerësi, ku nisin provat",
        ">",
        "percent",
        note=f"Prova e plotë arrihet në {V2.repeat_winner.share_full * 100:.0f}% "
        "(nuk ndryshon këtu).",
    ),
    "upheld_appeal_same_winner": Threshold(
        1, 1, 3, 1, "Ankesa të pranuara për këtë tender", "≥", "count"
    ),
    "bid_rotation": Threshold(
        V2.rotation.max_p_chance,
        0.01,
        V2.rotation.max_p_chance,
        0.01,
        "p, gjasa që modeli të jetë rastësi",
        "≤",
        "p",
        stricter_only=True,
        note="Vetëm më i rreptë: çiftet që grafi nuk i shënoi nuk ruhen, prandaj pragu "
        "nuk mund të lirohet pa e rillogaritur grafin.",
    ),
    "shared_owner_cobid": Threshold(
        1, 1, 3, 1, "Çifte ofertuesish me pronar të përbashkët", "≥", "count"
    ),
    "buyer_concentration": Threshold(
        V2.concentration.hhi_floor,
        V2.concentration.hhi_floor,
        0.90,
        0.01,
        "HHI e normalizuar e blerësit, ku nisin provat",
        ">",
        "decimal",
        stricter_only=True,
        note="Vetëm më i rreptë: nën 0,25 ekzekutimi nuk ruan nëse fituesi është ndër tre "
        "furnitorët kryesorë të blerësit.",
    ),
}
# non_open_procedure has no number to move: it is the procedure type.


@dataclass(frozen=True)
class Settings:
    weights: dict[str, float] = field(default_factory=lambda: dict(V2.weights))
    thresholds: dict[str, float] = field(
        default_factory=lambda: {c: float(t.default) for c, t in THRESHOLDS.items()}
    )
    anomaly_weight: float = V2.anomaly_weight

    def is_v2(self) -> bool:
        return self == Settings()

    def changed(self) -> list[str]:
        """Codes (and "anomaly") whose setting differs from v2."""
        d = Settings()
        out = [c for c in INDICATORS if self.weights[c] != d.weights[c]]
        out += [c for c in THRESHOLDS if self.thresholds[c] != d.thresholds[c] and c not in out]
        if self.anomaly_weight != d.anomaly_weight:
            out.append("anomaly")
        return out


def make_settings(
    weights: dict[str, float] | None = None,
    thresholds: dict[str, float] | None = None,
    anomaly_weight: float | None = None,
) -> Settings:
    """Settings from partial input: anything not given keeps its v2 value.

    Raises ValueError on an unknown code or a value outside its range.
    """
    s = Settings()
    w = dict(s.weights)
    for code, v in (weights or {}).items():
        if code not in w:
            raise ValueError(f"Tregues i panjohur: {code}")
        if not 0.0 <= v <= 1.0 or math.isnan(v):
            raise ValueError(f"Pesha e {code} duhet të jetë nga 0 deri në 1.")
        w[code] = float(v)
    t = dict(s.thresholds)
    for code, v in (thresholds or {}).items():
        spec = THRESHOLDS.get(code)
        if spec is None:
            raise ValueError(f"Ky tregues nuk ka prag: {code}")
        if math.isnan(v) or not spec.min - 1e-9 <= v <= spec.max + 1e-9:
            raise ValueError(f"Pragu i {code} duhet të jetë nga {spec.min:g} deri në {spec.max:g}.")
        t[code] = float(v)
    a = s.anomaly_weight if anomaly_weight is None else float(anomaly_weight)
    if not 0.0 <= a <= 1.0 or math.isnan(a):
        raise ValueError("Pesha e Isolation Forest duhet të jetë nga 0 deri në 1.")
    return Settings(w, t, a)


NETWORK = ("bid_rotation", "shared_owner_cobid", "buyer_concentration")

PRESETS: list[dict] = [
    {
        "code": "v2",
        "label": "Modeli v2 (i ngrirë)",
        "description": "Peshat dhe pragjet e modelit që përdor aplikacioni. Renditja është "
        "ajo e ruajtur.",
        "settings": Settings(),
    },
    {
        "code": "rules_only",
        "label": "Vetëm rregullat",
        "description": "Pa Isolation Forest: vetëm njëmbëdhjetë treguesit, me peshat e v2.",
        "settings": make_settings(anomaly_weight=0.0),
    },
    {
        "code": "no_network",
        "label": "Pa rrjetin",
        "description": "Pa tre sinjalet e rrjetit të kompanive: rotacioni i ofertave, pronari "
        "i përbashkët dhe përqendrimi i blerësit.",
        "settings": make_settings(weights={c: 0.0 for c in NETWORK}),
    },
]

# ------------------------------------------------------------- stored values


@dataclass
class Base:
    """The stored v2 values the exploration starts from, one row per tender, by key."""

    version: str
    stamp: tuple
    frame: pd.DataFrame
    fired_v2: dict[str, int]


_cache: dict[str, Base] = {}
_lock = threading.Lock()


def _stamp(db: Session, version: str) -> tuple:
    """Changes whenever the v2 rows are stored again (a run deletes and re-inserts them)."""
    n, last_id, last = db.execute(
        select(func.count(), func.max(RiskScore.id), func.max(RiskScore.computed_at)).where(
            RiskScore.model_version == version
        )
    ).one()
    return (n, last_id, str(last))


def _rotation_strength(ev: dict | None, p: float) -> float:
    """The pair score (1 − p) × alternation, with the alternation made exact again.

    The evidence keeps the alternation rounded to 4 decimals; it is a count of changes
    over (wins_a + wins_b − 1) turns, so the exact fraction can be recovered.
    """
    if not ev or "alternation" not in ev or p is None or pd.isna(p):
        return float(ev.get("strength", 0.0)) if ev else 0.0
    wins = ev.get("wins") or []
    turns = int(sum(wins)) - 1
    alt = float(ev["alternation"])
    if turns >= 1:
        alt = round(alt * turns) / turns
    return min(1.0, max(0.0, (1.0 - float(p)) * alt))


def load_base(db: Session) -> Base | None:
    """The stored v2 values, cached until a new v2 run is stored."""
    version = risk_version(db, "v2")
    if version is None:
        return None
    stamp = _stamp(db, version)
    with _lock:
        hit = _cache.get(version)
        if hit is not None and hit.stamp == stamp:
            return hit

    rows = db.execute(
        select(
            RiskScore.tender_id,
            Tender.source_tender_id,
            Tender.title,
            Tender.institution_id,
            RiskScore.subsector_code,
            RiskScore.score,
            RiskScore.rule_component,
            RiskScore.anomaly_component,
        )
        .join(Tender, Tender.id == RiskScore.tender_id)
        .where(RiskScore.model_version == version, Tender.dataset == Dataset.demo)
    ).all()
    df = pd.DataFrame(
        rows,
        columns=[
            "tender_id",
            "key",
            "title",
            "institution_id",
            "subsector",
            "score_v2",
            "rule_v2",
            "anomaly",
        ],
    )
    df = df.sort_values(["key", "tender_id"]).reset_index(drop=True)

    flags = pd.DataFrame(
        db.execute(
            select(
                RedFlag.tender_id,
                RedFlag.flag_code,
                RedFlag.triggered,
                RedFlag.observed_value,
                RedFlag.threshold,
            ).where(RedFlag.model_version == version)
        ).all(),
        columns=["tender_id", "code", "triggered", "obs", "thr"],
    )
    for col in ("obs", "thr", "triggered"):
        wide = flags.pivot(index="tender_id", columns="code", values=col)
        for code in INDICATORS:
            s = wide[code] if code in wide.columns else pd.Series(dtype=float)
            vals = df["tender_id"].map(s)
            if col == "triggered":
                df[f"{code}_on"] = vals.fillna(False).astype(bool)
            else:
                df[f"{code}_{col}"] = pd.to_numeric(vals, errors="coerce").astype(float)

    # Bid rotation: the strength of the tender's strongest flagged pair.
    rot = db.execute(
        select(RedFlag.tender_id, RedFlag.evidence).where(
            RedFlag.model_version == version,
            RedFlag.flag_code == "bid_rotation",
            RedFlag.triggered.is_(True),
        )
    ).all()
    ev = {int(t): e for t, e in rot}
    df["bid_rotation_s"] = [
        _rotation_strength(ev.get(int(t)), p) if int(t) in ev else 0.0
        for t, p in zip(df["tender_id"], df["bid_rotation_obs"], strict=True)
    ]
    # Repeat winner: the size of the tender's cell (buyer × subsector), as v2 counts it.
    df["rw_n"] = df.groupby(["institution_id", "subsector"])["tender_id"].transform("count")
    df["rank_v2"] = _ranks(df["score_v2"].to_numpy())

    base = Base(
        version=version,
        stamp=stamp,
        frame=df,
        fired_v2={c: int(df[f"{c}_on"].sum()) for c in INDICATORS},
    )
    with _lock:
        _cache.clear()
        _cache[version] = base
    return base


def clear_cache() -> None:
    with _lock:
        _cache.clear()


# ---------------------------------------------------------------- recompute


def strengths(df: pd.DataFrame, t: dict[str, float]) -> pd.DataFrame:
    """Each indicator's strength (0–1) under thresholds ``t``, from the stored values.

    Every formula is v2's own (app/risk/flags.py, app/risk/v2/indicators.py), applied to
    the stored observed value instead of the raw data.
    """
    s = pd.DataFrame(index=df.index)
    obs = {c: df[f"{c}_obs"] for c in INDICATORS}

    s["single_bidder"] = obs["single_bidder"].notna() & (obs["single_bidder"] <= t["single_bidder"])
    s["high_bid_ratio"] = obs["high_bid_ratio"].fillna(0) >= t["high_bid_ratio"]
    # The stored threshold is median × v2's fraction; the median is the same for any fraction.
    median = df["short_deadline_thr"] / _F.short_deadline_fraction
    days = obs["short_deadline"]
    s["short_deadline"] = days.notna() & (days < median * t["short_deadline"])
    s["non_open_procedure"] = df["non_open_procedure_on"]
    s["split_purchase"] = obs["split_purchase"] >= t["split_purchase"]
    s["upheld_appeal_institution"] = (
        obs["upheld_appeal_institution"] >= t["upheld_appeal_institution"]
    )

    rw = V2.repeat_winner
    share, n = obs["repeat_winner"], df["rw_n"]
    wins = (share * n).round().where(share.notna(), 0.0).fillna(0.0)
    floor = t["repeat_winner"]
    share_part = ((share - floor) / (rw.share_full - floor)).clip(0, 1)
    count_part = 1.0 - np.exp(-(wins - 1).clip(lower=0) / rw.count_scale)
    s["repeat_winner"] = (share_part * count_part).where(wins >= rw.min_wins, 0.0).fillna(0.0)

    s["upheld_appeal_same_winner"] = (
        obs["upheld_appeal_same_winner"] >= t["upheld_appeal_same_winner"]
    )
    p = obs["bid_rotation"]
    s["bid_rotation"] = df["bid_rotation_s"].where(p.notna() & (p <= t["bid_rotation"]), 0.0)
    s["shared_owner_cobid"] = obs["shared_owner_cobid"] >= t["shared_owner_cobid"]
    hfloor = t["buyer_concentration"]
    hhi = obs["buyer_concentration"]
    conc = ((hhi - hfloor) / (1 - hfloor)).clip(0, 1) if hfloor < 1 else hhi * 0
    s["buyer_concentration"] = conc.where(df["buyer_concentration_on"], 0.0).fillna(0.0)

    return s[INDICATORS].astype(float).clip(0.0, 1.0)


def _ranks(score: np.ndarray) -> np.ndarray:
    """1-based rank by score, highest first; ties keep the key order (as the tender list).

    The frame is sorted by key, so a stable sort on −score breaks ties by key.
    """
    order = np.argsort(-score, kind="stable")
    ranks = np.empty(len(score), dtype=int)
    ranks[order] = np.arange(1, len(score) + 1)
    return ranks


@dataclass
class Result:
    score: np.ndarray
    rank: np.ndarray
    fired: dict[str, int]


def compute(base: Base, settings: Settings) -> Result:
    """Scores and ranks under ``settings``. The v2 settings give back the stored scores."""
    df = base.frame
    if settings.is_v2():
        return Result(df["score_v2"].to_numpy(), df["rank_v2"].to_numpy(), dict(base.fired_v2))
    return recompute(base, settings)


def recompute(base: Base, settings: Settings) -> Result:
    """Always recompute, also for the v2 settings (the tests compare it with v2)."""
    df = base.frame
    s = strengths(df, settings.thresholds)
    rule, _ = rule_component(s, replace(V2, weights=settings.weights))
    a = settings.anomaly_weight
    raw = (1.0 - a) * rule + a * df["anomaly"]
    score = normalize_within(raw, df["subsector"]).to_numpy()
    fired = {c: int((s[c] > 0).sum()) for c in INDICATORS}
    return Result(score, _ranks(score), fired)


# ---------------------------------------------------------------- compare


def _row(df: pd.DataFrame, i: int, res: Result) -> dict:
    r = df.iloc[i]
    rank_v2, rank = int(r["rank_v2"]), int(res.rank[i])
    return {
        "id": int(r["tender_id"]),
        "key": r["key"],
        "title": r["title"],
        "subsector": SUBSECTOR_NAMES.get(r["subsector"], r["subsector"]),
        "score_v2": float(r["score_v2"]),
        "score": float(res.score[i]),
        "rank_v2": rank_v2,
        "rank": rank,
        "move": rank_v2 - rank,
    }


def compare(base: Base, settings: Settings, top_n: int = TOP_N) -> dict:
    """The new top ``top_n``, what entered and left it, and how far each tender moved."""
    df = base.frame
    res = compute(base, settings)
    rank_v2 = df["rank_v2"].to_numpy()
    n = len(df)

    top = []
    for i in np.argsort(res.rank)[:top_n]:
        row = _row(df, int(i), res)
        if row["rank_v2"] > top_n:
            row["status"] = "entered"
        elif row["move"] > 0:
            row["status"] = "up"
        elif row["move"] < 0:
            row["status"] = "down"
        else:
            row["status"] = "same"
        top.append(row)
    left_idx = np.where((rank_v2 <= top_n) & (res.rank > top_n))[0]
    left = sorted(
        ({**_row(df, int(i), res), "status": "left"} for i in left_idx),
        key=lambda r: r["rank_v2"],
    )

    d = (res.rank - rank_v2).astype(float)
    spearman = 1.0 - 6.0 * float((d**2).sum()) / (n * (n * n - 1)) if n > 1 else 1.0
    high_v2 = df["score_v2"].to_numpy() >= HIGH
    high = res.score >= HIGH
    moved = [r for r in top if r["status"] in ("up", "down")]
    return {
        "exploration": True,
        "stored": False,
        "base_version": base.version,
        "is_v2": settings.is_v2(),
        "changed": settings.changed(),
        "n_tenders": n,
        "top_n": top_n,
        "summary": {
            "entered": sum(1 for r in top if r["status"] == "entered"),
            "left": len(left),
            "up": sum(1 for r in moved if r["move"] > 0),
            "down": sum(1 for r in moved if r["move"] < 0),
            "same": sum(1 for r in top if r["status"] == "same"),
            "scores_changed": int((np.abs(res.score - df["score_v2"].to_numpy()) > 1e-9).sum()),
            "high_v2": int(high_v2.sum()),
            "high": int(high.sum()),
            "high_entered": int((high & ~high_v2).sum()),
            "high_left": int((~high & high_v2).sum()),
            "spearman": round(spearman, 4),
        },
        "fired": res.fired,
        "fired_v2": base.fired_v2,
        "top": top,
        "left": left,
    }


def meta(base: Base | None) -> dict:
    """The knobs, their v2 values and the presets, for the page."""
    d = Settings()
    return {
        "exploration": True,
        "stored": False,
        "base_version": base.version if base else None,
        "n_tenders": len(base.frame) if base else 0,
        "top_n": TOP_N,
        "anomaly_weight": d.anomaly_weight,
        "indicators": [
            {
                "code": c,
                "label": LABELS_SQ[c],
                "weight": d.weights[c],
                "fired_v2": base.fired_v2.get(c, 0) if base else 0,
                "network": c in NETWORK,
                "threshold": (
                    None
                    if c not in THRESHOLDS
                    else {
                        "default": float(THRESHOLDS[c].default),
                        "min": float(THRESHOLDS[c].min),
                        "max": float(THRESHOLDS[c].max),
                        "step": float(THRESHOLDS[c].step),
                        "name": THRESHOLDS[c].name,
                        "op": THRESHOLDS[c].op,
                        "unit": THRESHOLDS[c].unit,
                        "stricter_only": THRESHOLDS[c].stricter_only,
                        "note": THRESHOLDS[c].note,
                    }
                ),
            }
            for c in INDICATORS
        ],
        "presets": [
            {
                "code": p["code"],
                "label": p["label"],
                "description": p["description"],
                "weights": p["settings"].weights,
                "thresholds": p["settings"].thresholds,
                "anomaly_weight": p["settings"].anomaly_weight,
            }
            for p in PRESETS
        ],
    }

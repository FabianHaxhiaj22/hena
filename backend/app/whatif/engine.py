"""Re-rank the tenders under other settings of risk model v3 (the app's model) or v2, from
the values the frozen run stored.

How it stays cheap and honest
-----------------------------
A frozen run stores, per tender, every indicator's observed value and threshold
(``red_flags``) and the two components (``risk_scores``). Each indicator's strength under
a new threshold is recomputed from those stored values with the model's own formula, then
combined with the model's own code:

* **v3:** ``app.risk.v3.score.rule_component`` (families, corroboration across families)
  and ``combined_score`` (percentile of the blend of the overall and the within-subsector
  rank).
* **v2:** ``app.risk.v2.score.rule_component`` (noisy-OR) and
  ``app.risk.score.normalize_within`` (percentile in the subsector).

The Isolation Forest is never retrained: its stored component is reused and only its
weight changes (its inputs are tender features that no weight or threshold changes).
Nothing is written anywhere and no answer key is read.

With the frozen settings the recomputation gives exactly the stored scores (tested). Some
thresholds can only be made stricter, because the run does not store what a looser one
needs:

* ``bid_rotation``, v3 (graph 1.3): groups the test did not flag are not stored. The
  stored value is the p of the tender's strongest flagged group, which is also its
  smallest p, so a stricter limit is exact: the strength is graph 1.3's own formula
  ``strength(p, alpha)`` with the new alpha.
* ``bid_rotation``, v2 (graph 1.2): a tender keeps its strongest flagged pair; when that
  pair's p is above the new limit the tender loses the signal (even if a weaker pair of
  it would still pass: a small undercount).
* ``buyer_concentration`` (both): below the frozen floor the run does not store whether
  the winner is one of the buyer's top suppliers. Above it the result is exact.
"""

from __future__ import annotations

import math
import threading
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.explore.levels import HIGH, risk_version
from app.explore.search import SUBSECTOR_NAMES
from app.graph.turns import strength as turns_strength
from app.models import Dataset, RedFlag, RiskScore, Tender
from app.risk.score import normalize_within
from app.risk.v2.config import INDICATORS, RiskConfigV2
from app.risk.v2.indicators import LABELS_SQ as LABELS_V2
from app.risk.v2.score import rule_component as rule_v2
from app.risk.v3.config import FAMILY_OF, RiskConfigV3
from app.risk.v3.indicators import LABELS_SQ as LABELS_V3
from app.risk.v3.score import combined_score
from app.risk.v3.score import rule_component as rule_v3

V2 = RiskConfigV2()
V3 = RiskConfigV3()
CFG = {"v2": V2, "v3": V3}
MODELS = ("v3", "v2")
DEFAULT_MODEL = "v3"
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


# The ten indicators other than bid rotation are the same code with the same thresholds in
# v2 and v3 (v3 calls v2's functions), so they share their knobs.
_F = V2.flags
_SHARED: dict[str, Threshold] = {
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
if (V3.flags, V3.repeat_winner, V3.concentration) != (
    V2.flags,
    V2.repeat_winner,
    V2.concentration,
):  # pragma: no cover - a guard for a future model change
    raise RuntimeError("v3's shared thresholds differ from v2's: give v3 its own knobs.")

THRESHOLDS: dict[str, dict[str, Threshold]] = {
    "v2": {
        **_SHARED,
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
    },
    "v3": {
        **_SHARED,
        "bid_rotation": Threshold(
            V3.rotation.alpha,
            0.001,
            V3.rotation.alpha,
            0.001,
            "p e rregulluar, gjasa që radhët të jenë rastësi",
            "≤",
            "p",
            stricter_only=True,
            note="Vetëm më i rreptë: grupet që testi nuk i shënoi nuk ruhen, prandaj pragu "
            "nuk mund të lirohet pa e rillogaritur grafin. Më i rreptë është i saktë.",
        ),
    },
}
# Keep the order of INDICATORS in each dict.
THRESHOLDS = {m: {c: t[c] for c in INDICATORS if c in t} for m, t in THRESHOLDS.items()}
# non_open_procedure has no number to move: it is the procedure type.

# v3 only: how much a further family of evidence counts, and the rank balance.
CORROBORATION_RANGE = (0.0, 3.0, 0.1)
OVERALL_RANGE = (0.0, 1.0, 0.05)


@dataclass(frozen=True)
class Settings:
    model: str
    weights: dict[str, float]
    thresholds: dict[str, float]
    anomaly_weight: float
    # v3 only (None for v2).
    corroboration: float | None = None
    overall_weight: float | None = None

    def is_frozen(self) -> bool:
        return self == frozen_settings(self.model)

    def changed(self) -> list[str]:
        """Codes whose setting differs from the frozen model: indicator codes, then
        "anomaly", "corroboration" and "overall"."""
        d = frozen_settings(self.model)
        out = [c for c in INDICATORS if self.weights[c] != d.weights[c]]
        out += [
            c for c in self.thresholds if self.thresholds[c] != d.thresholds[c] and c not in out
        ]
        if self.anomaly_weight != d.anomaly_weight:
            out.append("anomaly")
        if self.corroboration != d.corroboration:
            out.append("corroboration")
        if self.overall_weight != d.overall_weight:
            out.append("overall")
        return out


def frozen_settings(model: str = DEFAULT_MODEL) -> Settings:
    """The settings of the frozen model: its weights, thresholds and forest weight."""
    if model not in CFG:
        raise ValueError(f"Model i panjohur: {model}")
    cfg = CFG[model]
    return Settings(
        model=model,
        weights={c: float(cfg.weights[c]) for c in INDICATORS},
        thresholds={c: float(t.default) for c, t in THRESHOLDS[model].items()},
        anomaly_weight=float(cfg.anomaly_weight),
        corroboration=float(V3.corroboration) if model == "v3" else None,
        overall_weight=float(V3.overall_weight) if model == "v3" else None,
    )


def _in(v: float, lo: float, hi: float) -> bool:
    return not math.isnan(v) and lo - 1e-9 <= v <= hi + 1e-9


def make_settings(
    model: str = DEFAULT_MODEL,
    weights: dict[str, float] | None = None,
    thresholds: dict[str, float] | None = None,
    anomaly_weight: float | None = None,
    corroboration: float | None = None,
    overall_weight: float | None = None,
) -> Settings:
    """Settings from partial input: anything not given keeps its frozen value.

    Raises ValueError on an unknown model or code, or a value outside its range.
    """
    s = frozen_settings(model)
    w = dict(s.weights)
    for code, v in (weights or {}).items():
        if code not in w:
            raise ValueError(f"Tregues i panjohur: {code}")
        if not _in(v, 0.0, 1.0):
            raise ValueError(f"Pesha e {code} duhet të jetë nga 0 deri në 1.")
        w[code] = float(v)
    t = dict(s.thresholds)
    for code, v in (thresholds or {}).items():
        spec = THRESHOLDS[model].get(code)
        if spec is None:
            raise ValueError(f"Ky tregues nuk ka prag: {code}")
        if not _in(v, spec.min, spec.max):
            raise ValueError(f"Pragu i {code} duhet të jetë nga {spec.min:g} deri në {spec.max:g}.")
        t[code] = float(v)
    a = s.anomaly_weight if anomaly_weight is None else float(anomaly_weight)
    if not _in(a, 0.0, 1.0):
        raise ValueError("Pesha e Isolation Forest duhet të jetë nga 0 deri në 1.")
    c, o = s.corroboration, s.overall_weight
    if model == "v2" and (corroboration is not None or overall_weight is not None):
        raise ValueError("Modeli v2 nuk ka përforcim nga familjet as renditje të përgjithshme.")
    if corroboration is not None:
        lo, hi, _ = CORROBORATION_RANGE
        if not _in(float(corroboration), lo, hi):
            raise ValueError(f"Përforcimi duhet të jetë nga {lo:g} deri në {hi:g}.")
        c = float(corroboration)
    if overall_weight is not None:
        lo, hi, _ = OVERALL_RANGE
        if not _in(float(overall_weight), lo, hi):
            raise ValueError("Pesha e renditjes së përgjithshme duhet të jetë nga 0 deri në 1.")
        o = float(overall_weight)
    return Settings(model, w, t, a, c, o)


NETWORK = ("bid_rotation", "shared_owner_cobid", "buyer_concentration")


def presets(model: str) -> list[dict]:
    """The quick comparisons offered for a model, frozen model first."""
    if model == "v2":
        return [
            {
                "code": "v2",
                "label": "Modeli v2 (i ngrirë)",
                "description": "Peshat dhe pragjet e modelit të mëparshëm. Renditja është "
                "ajo e ruajtur.",
                "settings": frozen_settings("v2"),
            },
            {
                "code": "rules_only",
                "label": "Vetëm rregullat",
                "description": "Pa Isolation Forest: vetëm njëmbëdhjetë treguesit, me peshat e v2.",
                "settings": make_settings("v2", anomaly_weight=0.0),
            },
            {
                "code": "no_network",
                "label": "Pa rrjetin",
                "description": "Pa tre sinjalet e rrjetit të kompanive: rotacioni i ofertave, "
                "pronari i përbashkët dhe përqendrimi i blerësit.",
                "settings": make_settings("v2", weights={c: 0.0 for c in NETWORK}),
            },
        ]
    return [
        {
            "code": "v3",
            "label": "Modeli v3 (i ngrirë)",
            "description": "Peshat, pragjet dhe rregullat e modelit të aplikacionit. Renditja "
            "është ajo e ruajtur.",
            "settings": frozen_settings("v3"),
        },
        {
            "code": "rules_only",
            "label": "Vetëm rregullat",
            "description": "Pa Isolation Forest: vetëm njëmbëdhjetë treguesit, me familjet dhe "
            "peshat e v3.",
            "settings": make_settings("v3", anomaly_weight=0.0),
        },
        {
            "code": "no_network",
            "label": "Pa rrjetin",
            "description": "Pa tre sinjalet e rrjetit të kompanive: fitoret me radhë, pronari i "
            "përbashkët dhe përqendrimi i blerësit.",
            "settings": make_settings("v3", weights={c: 0.0 for c in NETWORK}),
        },
        {
            "code": "within_subsector",
            "label": "Vetëm brenda nënsektorit",
            "description": "Tenderi krahasohet vetëm me nënsektorin e vet, si te v2. "
            "Gjithçka tjetër si te v3.",
            "settings": make_settings("v3", overall_weight=0.0),
        },
    ]


# ------------------------------------------------------------- stored values


@dataclass
class Base:
    """The stored values of one frozen run the exploration starts from, one row per
    tender, sorted by key."""

    model: str
    version: str
    stamp: tuple
    frame: pd.DataFrame
    fired_frozen: dict[str, int]


_cache: dict[str, Base] = {}
_lock = threading.Lock()


def _stamp(db: Session, version: str) -> tuple:
    """Changes whenever the model's rows are stored again (a run deletes and re-inserts)."""
    n, last_id, last = db.execute(
        select(func.count(), func.max(RiskScore.id), func.max(RiskScore.computed_at)).where(
            RiskScore.model_version == version
        )
    ).one()
    return (n, last_id, str(last))


def _rotation_strength_v2(ev: dict | None, p: float) -> float:
    """Graph 1.2's pair score (1 − p) × alternation, with the alternation made exact again.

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


def load_base(db: Session, model: str = DEFAULT_MODEL) -> Base | None:
    """The stored values of ``model``, cached until a new run of it is stored."""
    if model not in CFG:
        raise ValueError(f"Model i panjohur: {model}")
    version = risk_version(db, model)
    if version is None:
        return None
    stamp = _stamp(db, version)
    with _lock:
        hit = _cache.get(model)
        if hit is not None and hit.version == version and hit.stamp == stamp:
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
            "score_frozen",
            "rule_frozen",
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

    if model == "v2":
        # Bid rotation (graph 1.2): the strength of the tender's strongest flagged pair.
        rot = db.execute(
            select(RedFlag.tender_id, RedFlag.evidence).where(
                RedFlag.model_version == version,
                RedFlag.flag_code == "bid_rotation",
                RedFlag.triggered.is_(True),
            )
        ).all()
        ev = {int(t): e for t, e in rot}
        df["bid_rotation_s"] = [
            _rotation_strength_v2(ev.get(int(t)), p) if int(t) in ev else 0.0
            for t, p in zip(df["tender_id"], df["bid_rotation_obs"], strict=True)
        ]
    # Repeat winner: the size of the tender's cell (buyer × subsector), as v2 counts it.
    df["rw_n"] = df.groupby(["institution_id", "subsector"])["tender_id"].transform("count")
    df["rank_frozen"] = _ranks(df["score_frozen"].to_numpy())

    base = Base(
        model=model,
        version=version,
        stamp=stamp,
        frame=df,
        fired_frozen={c: int(df[f"{c}_on"].sum()) for c in INDICATORS},
    )
    with _lock:
        _cache[model] = base
    return base


def clear_cache() -> None:
    with _lock:
        _cache.clear()


# ---------------------------------------------------------------- recompute


def strengths(df: pd.DataFrame, t: dict[str, float], model: str = "v2") -> pd.DataFrame:
    """Each indicator's strength (0–1) under thresholds ``t``, from the stored values.

    Every formula is the model's own (app/risk/flags.py, app/risk/v2/indicators.py,
    app/graph/turns.py for v3's bid rotation), applied to the stored observed value
    instead of the raw data.
    """
    s = pd.DataFrame(index=df.index)
    obs = {c: df[f"{c}_obs"] for c in INDICATORS}

    s["single_bidder"] = obs["single_bidder"].notna() & (obs["single_bidder"] <= t["single_bidder"])
    s["high_bid_ratio"] = obs["high_bid_ratio"].fillna(0) >= t["high_bid_ratio"]
    # The stored threshold is median × the frozen fraction; the median is the same for any
    # fraction.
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
    if model == "v3":
        # Graph 1.3: the stored p is the tender's strongest (= smallest-p) flagged group.
        alpha = t["bid_rotation"]
        s["bid_rotation"] = [
            turns_strength(float(x), alpha) if pd.notna(x) and x <= alpha else 0.0 for x in p
        ]
    else:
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
    """Scores and ranks under ``settings``. The frozen settings give the stored scores."""
    df = base.frame
    if settings.is_frozen():
        return Result(
            df["score_frozen"].to_numpy(), df["rank_frozen"].to_numpy(), dict(base.fired_frozen)
        )
    return recompute(base, settings)


def recompute(base: Base, settings: Settings) -> Result:
    """Always recompute, also for the frozen settings (the tests compare it with them)."""
    if settings.model != base.model:
        raise ValueError("Cilësimet dhe vlerat e ruajtura janë të modeleve të ndryshme.")
    df = base.frame
    s = strengths(df, settings.thresholds, base.model)
    a = settings.anomaly_weight
    if base.model == "v3":
        cfg = replace(V3, weights=settings.weights, corroboration=settings.corroboration)
        rule, _ = rule_v3(s, cfg)
        raw = (1.0 - a) * rule + a * df["anomaly"]
        score, _ = combined_score(raw, df["subsector"], settings.overall_weight)
    else:
        rule, _ = rule_v2(s, replace(V2, weights=settings.weights))
        raw = (1.0 - a) * rule + a * df["anomaly"]
        score = normalize_within(raw, df["subsector"])
    score = score.to_numpy()
    fired = {c: int((s[c] > 0).sum()) for c in INDICATORS}
    return Result(score, _ranks(score), fired)


# ---------------------------------------------------------------- compare


def _row(df: pd.DataFrame, i: int, res: Result) -> dict:
    r = df.iloc[i]
    rank_frozen, rank = int(r["rank_frozen"]), int(res.rank[i])
    return {
        "id": int(r["tender_id"]),
        "key": r["key"],
        "title": r["title"],
        "subsector": SUBSECTOR_NAMES.get(r["subsector"], r["subsector"]),
        "score_frozen": float(r["score_frozen"]),
        "score": float(res.score[i]),
        "rank_frozen": rank_frozen,
        "rank": rank,
        "move": rank_frozen - rank,
    }


def compare(base: Base, settings: Settings, top_n: int = TOP_N) -> dict:
    """The new top ``top_n``, what entered and left it, and how far each tender moved."""
    df = base.frame
    res = compute(base, settings)
    rank_frozen = df["rank_frozen"].to_numpy()
    n = len(df)

    top = []
    for i in np.argsort(res.rank)[:top_n]:
        row = _row(df, int(i), res)
        if row["rank_frozen"] > top_n:
            row["status"] = "entered"
        elif row["move"] > 0:
            row["status"] = "up"
        elif row["move"] < 0:
            row["status"] = "down"
        else:
            row["status"] = "same"
        top.append(row)
    left_idx = np.where((rank_frozen <= top_n) & (res.rank > top_n))[0]
    left = sorted(
        ({**_row(df, int(i), res), "status": "left"} for i in left_idx),
        key=lambda r: r["rank_frozen"],
    )

    d = (res.rank - rank_frozen).astype(float)
    spearman = 1.0 - 6.0 * float((d**2).sum()) / (n * (n * n - 1)) if n > 1 else 1.0
    high_frozen = df["score_frozen"].to_numpy() >= HIGH
    high = res.score >= HIGH
    moved = [r for r in top if r["status"] in ("up", "down")]
    return {
        "exploration": True,
        "stored": False,
        "model": base.model,
        "base_version": base.version,
        "is_frozen": settings.is_frozen(),
        "changed": settings.changed(),
        "n_tenders": n,
        "top_n": top_n,
        "summary": {
            "entered": sum(1 for r in top if r["status"] == "entered"),
            "left": len(left),
            "up": sum(1 for r in moved if r["move"] > 0),
            "down": sum(1 for r in moved if r["move"] < 0),
            "same": sum(1 for r in top if r["status"] == "same"),
            "scores_changed": int((np.abs(res.score - df["score_frozen"].to_numpy()) > 1e-9).sum()),
            "high_frozen": int(high_frozen.sum()),
            "high": int(high.sum()),
            "high_entered": int((high & ~high_frozen).sum()),
            "high_left": int((~high & high_frozen).sum()),
            "spearman": round(spearman, 4),
        },
        "fired": res.fired,
        "fired_frozen": base.fired_frozen,
        "top": top,
        "left": left,
    }


def _settings_json(s: Settings) -> dict:
    out = {
        "weights": s.weights,
        "thresholds": s.thresholds,
        "anomaly_weight": s.anomaly_weight,
    }
    if s.model == "v3":
        out["corroboration"] = s.corroboration
        out["overall_weight"] = s.overall_weight
    return out


def meta(base: Base | None, model: str = DEFAULT_MODEL) -> dict:
    """The knobs, their frozen values and the presets, for the page."""
    d = frozen_settings(model)
    labels = LABELS_V3 if model == "v3" else LABELS_V2
    thresholds = THRESHOLDS[model]
    out = {
        "exploration": True,
        "stored": False,
        "model": model,
        "base_version": base.version if base else None,
        "n_tenders": len(base.frame) if base else 0,
        "top_n": TOP_N,
        "anomaly_weight": d.anomaly_weight,
        "indicators": [
            {
                "code": c,
                "label": labels[c],
                "weight": d.weights[c],
                "fired_frozen": base.fired_frozen.get(c, 0) if base else 0,
                "network": c in NETWORK,
                "family": FAMILY_OF[c] if model == "v3" else None,
                "threshold": (
                    None
                    if c not in thresholds
                    else {
                        "default": float(thresholds[c].default),
                        "min": float(thresholds[c].min),
                        "max": float(thresholds[c].max),
                        "step": float(thresholds[c].step),
                        "name": thresholds[c].name,
                        "op": thresholds[c].op,
                        "unit": thresholds[c].unit,
                        "stricter_only": thresholds[c].stricter_only,
                        "note": thresholds[c].note,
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
                **_settings_json(p["settings"]),
            }
            for p in presets(model)
        ],
    }
    if model == "v3":
        lo, hi, step = CORROBORATION_RANGE
        out["corroboration"] = {"default": d.corroboration, "min": lo, "max": hi, "step": step}
        lo, hi, step = OVERALL_RANGE
        out["overall_weight"] = {"default": d.overall_weight, "min": lo, "max": hi, "step": step}
    return out

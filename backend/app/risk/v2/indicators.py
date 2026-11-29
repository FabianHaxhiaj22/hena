"""The eleven indicators of risk model v2. Each adds four columns to the tender table:

    <code>       strength, 0–1 (yes/no flags are 0 or 1)
    <code>_obs   the observed value
    <code>_thr   the threshold or anchor that applied
    <code>_ev    evidence for the reason text (dict or None)

Six v1 red flags are kept as they were (app/risk/flags.py). The institution-level appeal
flag now counts only appeals at the institution in the year *before* the tender: the
tender's own appeal is the job of the new tender-level indicator. Repeat winner becomes
graded. Four indicators are new: upheld appeal with the same winner, and three network
signals computed with the company-graph code (app/graph/): bid rotation, shared-owner
co-bidding and buyer concentration.

Tenders: the columns listed in app/risk/flags.py.
Appeals: tender_id, institution_id, decided_on, upheld, complainant_id.
Bids:    tender_id, company_id.
Owners:  company_id, owner_key.
"""

import numpy as np
import pandas as pd

from app.graph.concentration import institution_concentration
from app.graph.network import win_edges
from app.graph.ownership import shared_owner_bidding, sister_pairs
from app.graph.rotation import participation, rotation_pairs
from app.risk import flags as v1
from app.risk.v2.config import INDICATORS, RiskConfigV2

LABELS_SQ = {
    "single_bidder": v1.LABELS_SQ["single_bidder"],
    "high_bid_ratio": v1.LABELS_SQ["high_bid_ratio"],
    "short_deadline": v1.LABELS_SQ["short_deadline"],
    "non_open_procedure": v1.LABELS_SQ["non_open_procedure"],
    "split_purchase": v1.LABELS_SQ["split_purchase"],
    "upheld_appeal_institution": "Institucion me ankesë të pranuar në KPP gjatë vitit të kaluar",
    "repeat_winner": v1.LABELS_SQ["repeat_winner"],
    "upheld_appeal_same_winner": "Ankesë e pranuar nga KPP, por kontrata shkoi te i njëjti fitues",
    "bid_rotation": "Rotacion i mundshëm i ofertave me një kompani tjetër",
    "shared_owner_cobid": "Ofertues me pronar të përbashkët në të njëjtin tender",
    "buyer_concentration": "Shpenzimet e institucionit të përqendruara te pak furnitorë",
}

V1_FLAGS = ("single_bidder", "high_bid_ratio", "short_deadline", "non_open_procedure")


def _set(df, code, strength, obs, thr, ev=None) -> None:
    df[code] = pd.Series(strength, index=df.index).astype(float).fillna(0.0).clip(0.0, 1.0)
    df[f"{code}_obs"] = obs
    df[f"{code}_thr"] = thr
    df[f"{code}_ev"] = ev if ev is not None else pd.Series([None] * len(df), index=df.index)


def graph_tenders(df: pd.DataFrame) -> pd.DataFrame:
    """The tender table in the shape the graph code expects."""
    return df[["tender_id", "institution_id", "winner_id", "subsector", "announced_on"]].assign(
        value=df["winning_bid"]
    )


# ------------------------------------------------------------------ v1 flags


def v1_flags(df: pd.DataFrame, appeals: pd.DataFrame, cfg: RiskConfigV2) -> pd.DataFrame:
    t = cfg.flags
    for fn in (v1.single_bidder, v1.high_bid_ratio, v1.short_deadline, v1.non_open_procedure):
        df = fn(df, t)
    df = v1.split_purchase(df, t)
    df = v1.upheld_appeal_institution(df, appeals, t)
    # Only the institution's history counts here; the tender's own appeal is judged by
    # upheld_appeal_same_winner.
    df["upheld_appeal_institution"] = df["upheld_appeal_institution_obs"] >= t.appeal_min_upheld
    for code in (*V1_FLAGS, "split_purchase", "upheld_appeal_institution"):
        _set(
            df,
            code,
            df[code].astype(float),
            df[f"{code}_obs"],
            df[f"{code}_thr"],
        )
    return df


# ------------------------------------------------------------- repeat winner


def repeat_winner(df: pd.DataFrame, cfg: RiskConfigV2) -> pd.DataFrame:
    """Evidence that grows with the winner's share of the cell and its number of wins."""
    rw = cfg.repeat_winner
    keys = ["institution_id", "subsector"]
    n = df.groupby(keys)["tender_id"].transform("count")
    wins = df.groupby([*keys, "winner_id"])["tender_id"].transform("count")
    has = df["winner_id"].notna() & df["institution_id"].notna()
    wins = wins.where(has, 0).fillna(0)
    share = (wins / n).where(has)
    share_part = ((share - rw.share_floor) / (rw.share_full - rw.share_floor)).clip(0, 1)
    count_part = 1.0 - np.exp(-(wins - 1).clip(lower=0) / rw.count_scale)
    strength = (share_part * count_part).where(wins >= rw.min_wins, 0.0).fillna(0.0)
    ev = [
        {"wins": int(w), "cell_tenders": int(c), "share": round(float(s), 4)} if st > 0 else None
        for w, c, s, st in zip(wins, n, share.fillna(0), strength, strict=True)
    ]
    _set(df, "repeat_winner", strength, share, rw.share_floor, pd.Series(ev, index=df.index))
    return df


# ----------------------------------------------------- appeal, same winner


def upheld_appeal_same_winner(df: pd.DataFrame, appeals: pd.DataFrame) -> pd.DataFrame:
    """The tender has an upheld KPP appeal, and the contract still went to a company
    other than the complainant: the challenged award stood.

    When the complainant itself won, the remedy worked and nothing fires. An upheld
    appeal with an unknown complainant counts: nothing shows the award changed.
    """
    count = pd.Series(0.0, index=df.index)
    if len(appeals):
        up = appeals[appeals["upheld"].fillna(False).astype(bool)]
        winner = dict(zip(df["tender_id"], df["winner_id"], strict=True))
        hits: dict = {}
        for r in up.itertuples(index=False):
            w = winner.get(r.tender_id)
            if w is None or pd.isna(w):
                continue
            c = getattr(r, "complainant_id", None)
            if c is None or pd.isna(c) or int(c) != int(w):
                hits[r.tender_id] = hits.get(r.tender_id, 0) + 1
        count = df["tender_id"].map(hits).fillna(0.0).astype(float)
    _set(df, "upheld_appeal_same_winner", (count >= 1).astype(float), count, 1.0)
    return df


# ---------------------------------------------------------- network signals


def bid_rotation(df: pd.DataFrame, bids: pd.DataFrame, cfg: RiskConfigV2) -> pd.DataFrame:
    """Strength = score of the best flagged rotation pair the tender belongs to,
    (1 − p_chance) × alternation; ≥ 0.375 for every flagged pair, 0 otherwise."""
    pairs = rotation_pairs(graph_tenders(df), bids, cfg.rotation)
    best: dict[int, dict] = {}
    flagged = pairs[pairs["flagged"].astype(bool)]
    for p in flagged.sort_values("score", ascending=False).itertuples():
        for tid in p.tender_ids:
            best.setdefault(int(tid), p._asdict())
    strength, obs, ev = [], [], []
    for tid, w in zip(df["tender_id"], df["winner_id"], strict=True):
        p = best.get(int(tid))
        if p is None:
            strength.append(0.0)
            obs.append(np.nan)
            ev.append(None)
            continue
        partner = p["company_b_id"] if w == p["company_a_id"] else p["company_a_id"]
        strength.append(float(p["score"]))
        obs.append(float(p["p_chance"]))
        ev.append(
            {
                "partner_id": int(partner),
                "alternation": round(float(p["alternation"]), 4),
                "p_chance": round(float(p["p_chance"]), 6),
                "cover_bids": int(p["cover_bids"]),
                "wins": [int(p["wins_a"]), int(p["wins_b"])],
                "cell_tenders": int(p["cell_tenders"]),
            }
        )
    _set(
        df,
        "bid_rotation",
        pd.Series(strength, index=df.index),
        pd.Series(obs, index=df.index),
        cfg.rotation.max_p_chance,
        pd.Series(ev, index=df.index),
    )
    return df


def shared_owner_cobid(df: pd.DataFrame, bids: pd.DataFrame, owners: pd.DataFrame) -> pd.DataFrame:
    """Two bidders of the tender share an owner (sister companies)."""
    gt = graph_tenders(df).dropna(subset=["institution_id"])
    hits = shared_owner_bidding(participation(gt, bids), sister_pairs(owners))
    n = df["tender_id"].map(lambda t: len(hits.get(int(t), []))).astype(float)
    ev = df["tender_id"].map(lambda t: {"pairs": hits[int(t)]} if int(t) in hits else None)
    _set(df, "shared_owner_cobid", (n >= 1).astype(float), n, 1.0, ev)
    return df


def buyer_concentration(df: pd.DataFrame, cfg: RiskConfigV2) -> pd.DataFrame:
    """Size-normalised HHI of the buyer's spending, for tenders won by its top-k suppliers."""
    cc = cfg.concentration
    edges = win_edges(graph_tenders(df))
    conc = institution_concentration(edges, cc.top_k).set_index("institution_id")
    ranked = edges.sort_values(
        ["institution_id", "value", "wins", "company_id"], ascending=[True, False, False, True]
    )
    ranked["rank"] = ranked.groupby("institution_id").cumcount() + 1
    rank = ranked.set_index(["institution_id", "company_id"])["rank"].to_dict()

    strength, obs, ev = [], [], []
    for i, w in zip(df["institution_id"], df["winner_id"], strict=True):
        if pd.isna(i) or pd.isna(w) or int(i) not in conc.index:
            strength.append(0.0)
            obs.append(np.nan)
            ev.append(None)
            continue
        c = conc.loc[int(i)]
        n, hhi = int(c["n_tenders"]), float(c["hhi"])
        hhi_n = (hhi - 1 / n) / (1 - 1 / n) if n >= 2 else 0.0
        r = rank.get((int(i), int(w)))
        s = 0.0
        if n >= cc.min_tenders and r is not None and r <= cc.top_k:
            s = min(1.0, max(0.0, (hhi_n - cc.hhi_floor) / (1 - cc.hhi_floor)))
        strength.append(s)
        obs.append(hhi_n)
        ev.append(
            {
                "hhi": round(hhi, 4),
                "hhi_normalised": round(hhi_n, 4),
                "n_tenders": n,
                "winner_rank": r,
                "topk_share": round(float(c["topk_share"]), 4),
            }
            if s > 0
            else None
        )
    _set(
        df,
        "buyer_concentration",
        pd.Series(strength, index=df.index),
        pd.Series(obs, index=df.index),
        cc.hhi_floor,
        pd.Series(ev, index=df.index),
    )
    return df


def compute_indicators(
    df: pd.DataFrame,
    appeals: pd.DataFrame,
    bids: pd.DataFrame,
    owners: pd.DataFrame,
    cfg: RiskConfigV2,
) -> pd.DataFrame:
    df = df.copy()
    if "complainant_id" not in appeals.columns:
        appeals = appeals.assign(complainant_id=None)
    df = v1_flags(df, appeals, cfg)
    df = repeat_winner(df, cfg)
    df = upheld_appeal_same_winner(df, appeals)
    df = bid_rotation(df, bids, cfg)
    df = shared_owner_cobid(df, bids, owners)
    df = buyer_concentration(df, cfg)
    missing = [c for c in INDICATORS if c not in df.columns]
    if missing:
        raise RuntimeError(f"indicators not computed: {missing}")
    return df

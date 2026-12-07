"""The eleven indicators of risk model v3.

Ten are computed by v2's own functions (app/risk/v2/indicators.py), unchanged. Bid rotation
comes from graph 1.3 (app/graph/turns.py): a small group of companies taking turns at one
buyer, judged against chance, with cover bids as supporting evidence. Same four columns per
indicator as v2: <code>, <code>_obs, <code>_thr, <code>_ev.
"""

import numpy as np
import pandas as pd

from app.graph.turns import turn_taking_groups
from app.risk.v2 import indicators as v2
from app.risk.v3.config import INDICATORS, RiskConfigV3

LABELS_SQ = {
    **v2.LABELS_SQ,
    "bid_rotation": "Kompani që fitojnë me radhë te i njëjti institucion",
}


def _sig(x, digits: int = 4):
    """A probability to 4 significant digits (very small ones must not round to 0)."""
    return None if x is None or pd.isna(x) else float(f"{float(x):.{digits}g}")


def bid_rotation(df: pd.DataFrame, bids: pd.DataFrame, cfg: RiskConfigV3) -> pd.DataFrame:
    """Strength = the strength of the strongest flagged group whose wins include the tender
    (0.5 at the test's threshold, up to 1); observed value = that group's p_adjusted."""
    groups = turn_taking_groups(v2.graph_tenders(df), bids, cfg.rotation)
    best: dict[int, dict] = {}
    flagged = groups[groups["flagged"].astype(bool)]
    ranked = flagged.assign(first=flagged["members"].map(min)).sort_values(
        ["strength", "p_adjusted", "first"], ascending=[False, True, True]
    )
    for g in ranked.to_dict("records"):
        for tid in g["tender_ids"]:
            best.setdefault(int(tid), g)
    strength, obs, ev = [], [], []
    for tid, w in zip(df["tender_id"], df["winner_id"], strict=True):
        g = best.get(int(tid))
        if g is None:
            strength.append(0.0)
            obs.append(np.nan)
            ev.append(None)
            continue
        strength.append(float(g["strength"]))
        obs.append(float(g["p_adjusted"]))
        ev.append(
            {
                "members": [int(c) for c in g["members"]],
                "partner_ids": [int(c) for c in g["members"] if c != w],
                "turns": [int(x) for x in g["turns"]],
                "changes": int(g["changes"]),
                "alternation": round(float(g["alternation"]), 4),
                "group_share": round(float(g["group_share"]), 4),
                "cover_bids": int(g["cover_bids"]),
                "outside_tenders": int(g["outside_tenders"]),
                "cell_tenders": int(g["cell_tenders"]),
                "candidates": int(g["candidates"]),
                "tested": int(g["tested"]),
                "p_turns": _sig(g["p_turns"]),
                "p_cover": _sig(g["p_cover"]),
                "p_adjusted": _sig(g["p_adjusted"]),
            }
        )
    v2._set(
        df,
        "bid_rotation",
        pd.Series(strength, index=df.index),
        pd.Series(obs, index=df.index),
        cfg.rotation.alpha,
        pd.Series(ev, index=df.index),
    )
    return df


def compute_indicators(
    df: pd.DataFrame,
    appeals: pd.DataFrame,
    bids: pd.DataFrame,
    owners: pd.DataFrame,
    cfg: RiskConfigV3,
) -> pd.DataFrame:
    df = df.copy()
    if "complainant_id" not in appeals.columns:
        appeals = appeals.assign(complainant_id=None)
    df = v2.v1_flags(df, appeals, cfg)
    df = v2.repeat_winner(df, cfg)
    df = v2.upheld_appeal_same_winner(df, appeals)
    df = bid_rotation(df, bids, cfg)
    df = v2.shared_owner_cobid(df, bids, owners)
    df = v2.buyer_concentration(df, cfg)
    missing = [c for c in INDICATORS if c not in df.columns]
    if missing:
        raise RuntimeError(f"indicators not computed: {missing}")
    return df

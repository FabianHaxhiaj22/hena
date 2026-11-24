"""Red flags. Each function adds three columns to the tender table:

    <code>      triggered (bool)
    <code>_obs  the observed value
    <code>_thr  the threshold that applied

Required tender columns: tender_id, institution_id, subsector, procedure_type,
num_bidders, winning_bid, ceiling, announced_on (date), deadline (datetime), winner_id.
Appeals table: tender_id, institution_id, decided_on (date), upheld (bool or None).
"""

import numpy as np
import pandas as pd

from app.risk.config import FlagThresholds

FLAGS = [
    "single_bidder",
    "high_bid_ratio",
    "short_deadline",
    "repeat_winner",
    "non_open_procedure",
    "split_purchase",
    "upheld_appeal_institution",
]

LABELS_SQ = {
    "single_bidder": "Vetëm një ofertues",
    "high_bid_ratio": "Oferta fituese shumë afër fondit limit",
    "short_deadline": "Afat shumë i shkurtër për ofertim",
    "repeat_winner": "I njëjti fitues te i njëjti institucion",
    "non_open_procedure": "Procedurë jo e hapur",
    "split_purchase": "Blerje të copëzuara nën pragun e vlerës së vogël",
    "upheld_appeal_institution": "Institucion me ankesë të pranuar në KPP",
}


def deadline_days(df: pd.DataFrame) -> pd.Series:
    """Whole days from announcement to the submission deadline (never negative).

    Postgres returns the deadline timezone-aware, SQLite naive: both become UTC dates.
    """
    start = pd.to_datetime(df["announced_on"])
    end = pd.to_datetime(df["deadline"], utc=True).dt.tz_convert(None).dt.normalize()
    return (end - start).dt.days.clip(lower=0)


def single_bidder(df: pd.DataFrame, t: FlagThresholds) -> pd.DataFrame:
    df["single_bidder_obs"] = df["num_bidders"].astype(float)
    df["single_bidder_thr"] = float(t.single_bidder_max_bids)
    bids = df["num_bidders"]
    df["single_bidder"] = bids.notna() & (bids <= t.single_bidder_max_bids)
    return df


def high_bid_ratio(df: pd.DataFrame, t: FlagThresholds) -> pd.DataFrame:
    ratio = df["winning_bid"] / df["ceiling"].where(df["ceiling"] > 0)
    df["high_bid_ratio_obs"] = ratio
    df["high_bid_ratio_thr"] = t.high_bid_ratio
    df["high_bid_ratio"] = ratio.fillna(0) >= t.high_bid_ratio
    return df


def short_deadline(df: pd.DataFrame, t: FlagThresholds) -> pd.DataFrame:
    days = deadline_days(df)
    median = days.groupby(df["procedure_type"]).transform("median")
    thr = median * t.short_deadline_fraction
    df["short_deadline_obs"] = days
    df["short_deadline_thr"] = thr
    df["short_deadline"] = days.notna() & (days < thr)
    return df


def repeat_winner(df: pd.DataFrame, t: FlagThresholds) -> pd.DataFrame:
    keys = ["institution_id", "subsector"]
    group_n = df.groupby(keys)["tender_id"].transform("count")
    wins = df.groupby([*keys, "winner_id"])["tender_id"].transform("count")
    share = wins / group_n
    df["repeat_winner_obs"] = share
    df["repeat_winner_thr"] = t.repeat_winner_share
    df["repeat_winner"] = (
        df["winner_id"].notna()
        & (group_n >= t.repeat_winner_min_tenders)
        & (wins >= t.repeat_winner_min_wins)
        & (share >= t.repeat_winner_share)
    )
    return df


def non_open_procedure(df: pd.DataFrame, t: FlagThresholds) -> pd.DataFrame:
    df["non_open_procedure_obs"] = np.nan
    df["non_open_procedure_thr"] = np.nan
    df["non_open_procedure"] = df["procedure_type"].isin(t.non_open_procedures)
    return df


def split_purchase(df: pd.DataFrame, t: FlagThresholds) -> pd.DataFrame:
    """Clusters of small-value purchases just under the threshold (sliding date window)."""
    lo, hi = t.split_lower_fraction * t.small_value_threshold, t.small_value_threshold
    near = (
        (df["procedure_type"] == "small_value")
        & (df["winning_bid"] >= lo)
        & (df["winning_bid"] < hi)
    )
    counts = pd.Series(0.0, index=df.index)
    flagged = pd.Series(False, index=df.index)
    window = pd.Timedelta(days=t.split_window_days)
    cand = df[near].assign(_d=pd.to_datetime(df.loc[near, "announced_on"]))
    for _, g in cand.groupby(["institution_id", "subsector"]):
        g = g.sort_values("_d")
        dates = g["_d"].to_numpy()
        for i, idx in enumerate(g.index):
            # tenders of this group within ±window of this one
            n = int(((dates >= dates[i] - window) & (dates <= dates[i] + window)).sum())
            counts[idx] = n
            if n >= t.split_min_count:
                flagged[idx] = True
    df["split_purchase_obs"] = counts.where(near)
    df["split_purchase_thr"] = float(t.split_min_count)
    df["split_purchase"] = flagged
    return df


def upheld_appeal_institution(
    df: pd.DataFrame, appeals: pd.DataFrame, t: FlagThresholds
) -> pd.DataFrame:
    counts = pd.Series(0.0, index=df.index)
    own = pd.Series(False, index=df.index)
    if len(appeals):
        up = appeals[appeals["upheld"].fillna(False).astype(bool)].copy()
        up["decided_on"] = pd.to_datetime(up["decided_on"])
        own = df["tender_id"].isin(set(up["tender_id"]))
        by_inst = {k: g["decided_on"].to_numpy() for k, g in up.groupby("institution_id")}
        window = np.timedelta64(t.appeal_window_days, "D")
        announced = pd.to_datetime(df["announced_on"]).to_numpy()
        for pos, (idx, inst) in enumerate(df["institution_id"].items()):
            dates = by_inst.get(inst)
            if dates is not None:
                a = announced[pos]
                counts[idx] = float(((dates <= a) & (dates >= a - window)).sum())
    df["upheld_appeal_institution_obs"] = counts
    df["upheld_appeal_institution_thr"] = float(t.appeal_min_upheld)
    df["upheld_appeal_institution"] = own | (counts >= t.appeal_min_upheld)
    return df


def compute_flags(df: pd.DataFrame, appeals: pd.DataFrame, t: FlagThresholds) -> pd.DataFrame:
    df = df.copy()
    for fn in (
        single_bidder,
        high_bid_ratio,
        short_deadline,
        repeat_winner,
        non_open_procedure,
        split_purchase,
    ):
        df = fn(df, t)
    return upheld_appeal_institution(df, appeals, t)

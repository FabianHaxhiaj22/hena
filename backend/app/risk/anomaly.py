"""Isolation Forest per (subsector, procedure type), explained with SHAP.

An Isolation Forest isolates a tender by random splits; tenders that are isolated in
few splits (short average path) are unusual. SHAP's TreeExplainer decomposes each
tender's average path length into per-feature contributions. A NEGATIVE contribution
shortens the path, i.e. pushes the tender towards "unusual".
"""

import numpy as np
import pandas as pd
import shap
from sklearn.ensemble import IsolationForest

from app.risk.config import RiskConfig
from app.risk.flags import deadline_days

FEATURES = [
    "bid_ratio",
    "log_bids",
    "log_deadline_days",
    "log_value",
    "winner_share_institution",
    "winner_share_subsector",
]
FEATURE_LABELS_SQ = {
    "bid_ratio": "Raporti oferta fituese / fondi limit",
    "log_bids": "Numri i ofertave",
    "log_deadline_days": "Afati i ofertimit",
    "log_value": "Vlera e kontratës",
    "winner_share_institution": "Pesha e fituesit te ky institucion",
    "winner_share_subsector": "Pesha e fituesit në nënsektor",
    "procedure": "Lloji i procedurës",
    "other": "Kombinim i pazakontë i karakteristikave (pa një shkak të vetëm)",
}


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    f = pd.DataFrame(index=df.index)
    ratio = df["winning_bid"] / df["ceiling"].where(df["ceiling"] > 0)
    f["bid_ratio"] = ratio.clip(upper=1.5)
    f["log_bids"] = np.log1p(df["num_bidders"].astype(float))
    f["log_deadline_days"] = np.log1p(deadline_days(df).astype(float))
    f["log_value"] = np.log1p(df["winning_bid"].astype(float))
    inst_n = df.groupby("institution_id")["tender_id"].transform("count")
    inst_w = df.groupby(["institution_id", "winner_id"])["tender_id"].transform("count")
    f["winner_share_institution"] = inst_w / inst_n
    sub_n = df.groupby("subsector")["tender_id"].transform("count")
    sub_w = df.groupby(["subsector", "winner_id"])["tender_id"].transform("count")
    f["winner_share_subsector"] = sub_w / sub_n
    return f.fillna(f.median(numeric_only=True)).fillna(0.0)


def assign_groups(df: pd.DataFrame, min_group: int) -> pd.Series:
    """(subsector|procedure) if big enough, else (subsector|*), else (*|*)."""
    exact = df["subsector"] + "|" + df["procedure_type"]
    sizes = exact.map(exact.value_counts())
    group = exact.where(sizes >= min_group, df["subsector"] + "|*")
    pooled_sizes = group.map(group.value_counts())
    return group.where((pooled_sizes >= min_group) | ~group.str.endswith("|*"), "*|*")


def score_anomalies(df: pd.DataFrame, cfg: RiskConfig) -> tuple[pd.Series, pd.DataFrame, pd.Series]:
    """Return (anomaly component 0..1, per-feature contributions towards anomaly, group)."""
    feats = build_features(df)
    groups = assign_groups(df, cfg.iforest_min_group)
    component = pd.Series(0.0, index=df.index)
    contrib = pd.DataFrame(0.0, index=df.index, columns=[*FEATURES, "procedure", "other"])

    for name, idx in groups.groupby(groups).groups.items():
        X = feats.loc[idx, FEATURES]
        cols = list(FEATURES)
        if name.endswith("|*"):  # pooled: procedure type becomes a feature
            dummies = pd.get_dummies(df.loc[idx, "procedure_type"], prefix="proc", dtype=float)
            X = pd.concat([X, dummies], axis=1)
            cols = list(X.columns)
        if len(X) < 10:  # too few to learn "normal": no anomaly signal
            continue
        model = IsolationForest(
            n_estimators=cfg.iforest_trees,
            contamination="auto",
            random_state=cfg.random_state,
        ).fit(X.to_numpy())
        raw = -model.score_samples(X.to_numpy())  # higher = more anomalous
        component.loc[idx] = pd.Series(raw, index=idx).rank(pct=True)
        sv = shap.TreeExplainer(model).shap_values(X.to_numpy())
        toward = np.clip(-sv, 0, None)  # only what pushes towards "unusual"
        frame = pd.DataFrame(toward, index=idx, columns=cols)
        for c in FEATURES:
            contrib.loc[idx, c] = frame[c]
        proc_cols = [c for c in cols if c.startswith("proc_")]
        if proc_cols:
            contrib.loc[idx, "procedure"] = frame[proc_cols].sum(axis=1)
        # Nothing pushes towards "unusual": the (small) anomaly part has no single cause.
        none = frame.sum(axis=1) == 0
        contrib.loc[none[none].index, "other"] = 1.0
    return component, contrib, groups

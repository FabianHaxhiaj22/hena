"""Combine red flags and the anomaly component into a 0–100 score within each subsector.

raw = rule_weight × rule component + anomaly_weight × anomaly component
    rule component    = sum of the weights of triggered flags, capped at 1
    anomaly component = percentile of the Isolation Forest anomaly score in its group
score = percentile rank of raw within the tender's subsector × 100

Reasons decompose raw exactly into additive parts. Each triggered flag contributes
rule_weight × its weight (scaled down if the cap applied). The anomaly part
(anomaly_weight × component) is split across features in proportion to their SHAP
contributions towards "unusual".
"""

import numpy as np
import pandas as pd

from app.risk.anomaly import FEATURE_LABELS_SQ, FEATURES, build_features, score_anomalies
from app.risk.config import RiskConfig
from app.risk.flags import FLAGS, LABELS_SQ, compute_flags

NO_SIGNAL_SQ = "Asnjë sinjal rreziku: tenderi ngjan me tenderët e tjerë të grupit të vet."


def rule_component(df: pd.DataFrame, cfg: RiskConfig) -> tuple[pd.Series, pd.DataFrame]:
    weights = pd.DataFrame({f: df[f].astype(float) * cfg.flag_weights[f] for f in FLAGS})
    total = weights.sum(axis=1)
    capped = total.clip(upper=1.0)
    scale = (capped / total).where(total > 0, 0.0)
    return capped, weights.mul(scale, axis=0)


def normalize_within(raw: pd.Series, by: pd.Series) -> pd.Series:
    """Percentile rank (0–100) of raw within each group; ties share the average rank."""
    return (raw.groupby(by).rank(pct=True, method="average") * 100).round(1)


def _fmt(code: str, value: float) -> str:
    if code in (
        "bid_ratio",
        "high_bid_ratio",
        "winner_share_institution",
        "winner_share_subsector",
        "repeat_winner",
    ):
        return f"{value * 100:.0f}%"
    if code in ("log_bids",):
        return f"{np.expm1(value):.0f}"
    if code in ("log_deadline_days",):
        return f"{np.expm1(value):.0f} ditë"
    if code in ("log_value",):
        return f"{np.expm1(value):,.0f} lekë".replace(",", " ")
    return f"{value:g}"


def score(df: pd.DataFrame, appeals: pd.DataFrame, cfg: RiskConfig) -> pd.DataFrame:
    """Return df with flags, components, score and reasons (one row per tender)."""
    out = compute_flags(df, appeals, cfg.flags)
    rule, flag_parts = rule_component(out, cfg)
    anomaly, feat_contrib, groups = score_anomalies(out, cfg)

    shares = feat_contrib.div(feat_contrib.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)
    anomaly_parts = shares.mul(cfg.anomaly_weight * anomaly, axis=0)
    rule_parts = flag_parts * cfg.rule_weight

    out["rule_component"] = rule
    out["anomaly_component"] = anomaly
    out["raw_score"] = cfg.rule_weight * rule + cfg.anomaly_weight * anomaly
    out["score"] = normalize_within(out["raw_score"], out["subsector"])
    out["iforest_group"] = groups

    feats = build_features(out)  # feature values for the reason text
    reasons = []
    for idx in out.index:
        items = []
        for f in FLAGS:
            c = float(rule_parts.at[idx, f])
            if c > 0:
                obs = out.at[idx, f"{f}_obs"]
                items.append(
                    {
                        "kind": "flag",
                        "code": f,
                        "label": LABELS_SQ[f],
                        "value": None if pd.isna(obs) else round(float(obs), 4),
                        "threshold": None
                        if pd.isna(out.at[idx, f"{f}_thr"])
                        else round(float(out.at[idx, f"{f}_thr"]), 4),
                        "contribution": round(c, 4),
                    }
                )
        for f in [*FEATURES, "procedure", "other"]:
            c = float(anomaly_parts.at[idx, f])
            if c > 0:
                value = None if f in ("procedure", "other") else float(feats.at[idx, f])
                items.append(
                    {
                        "kind": "feature",
                        "code": f,
                        "label": FEATURE_LABELS_SQ[f],
                        "value": None if value is None else round(value, 4),
                        "display": out.at[idx, "procedure_type"]
                        if f == "procedure"
                        else None
                        if f == "other"
                        else _fmt(f, value),
                        "contribution": round(c, 4),
                    }
                )
        items.sort(key=lambda x: -x["contribution"])
        if not items:  # every tender gets a reason, also the unremarkable ones
            items = [
                {
                    "kind": "none",
                    "code": "none",
                    "label": NO_SIGNAL_SQ,
                    "value": None,
                    "contribution": 0.0,
                }
            ]
        reasons.append(items[: cfg.max_reasons])
    out["reasons"] = reasons
    return out

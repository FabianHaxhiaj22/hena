"""Risk model v2: combine the eleven indicators and the Isolation Forest into a 0–100 score.

rule component    = 1 − Π (1 − weight_i × strength_i)     (noisy-OR, 0 ≤ rule < 1)
anomaly component = percentile of the Isolation Forest score in its group (as in v1)
raw               = rule_weight × rule + anomaly_weight × anomaly       (0.90 / 0.10)
score             = percentile rank of raw within the tender's subsector × 100

Why noisy-OR and not v1's capped sum: with eleven indicators a capped sum saturates, and
every tender at the cap ties at the very top of the list, the part an analyst reads
first. Noisy-OR treats each indicator as an independent piece of evidence that covers
part of the remaining distance to 1: more evidence always ranks higher, with
diminishing returns, and one weak signal stays small.

Reasons decompose raw exactly. The rule part (rule_weight × rule) is split across the
indicators in proportion to −log(1 − weight_i × strength_i), the additive form of the
noisy-OR. The anomaly part (anomaly_weight × anomaly) is split across features in
proportion to their SHAP contributions towards "unusual", as in v1.
"""

import numpy as np
import pandas as pd

from app.risk.anomaly import FEATURE_LABELS_SQ, FEATURES, build_features, score_anomalies
from app.risk.score import NO_SIGNAL_SQ, _fmt, normalize_within
from app.risk.v2.config import INDICATORS, RiskConfigV2
from app.risk.v2.indicators import LABELS_SQ, compute_indicators


def rule_component(df: pd.DataFrame, cfg: RiskConfigV2) -> tuple[pd.Series, pd.DataFrame]:
    """Noisy-OR of the indicators and each indicator's exact share of it."""
    p = pd.DataFrame({c: df[c].astype(float) * cfg.weights[c] for c in INDICATORS})
    logs = -np.log1p(-p.clip(upper=1 - 1e-12))
    total = logs.sum(axis=1)
    rule = 1.0 - np.exp(-total)
    shares = logs.div(total.where(total > 0), axis=0).fillna(0.0)
    return rule, shares.mul(rule, axis=0)


def _display(code: str, row: pd.Series) -> str | None:
    ev = row.get(f"{code}_ev")
    if code == "repeat_winner" and ev:
        return f"{ev['wins']} nga {ev['cell_tenders']} tenderë ({ev['share'] * 100:.0f}%)"
    if code == "bid_rotation" and ev:
        text = f"radhitje {ev['alternation'] * 100:.0f}%, p = {ev['p_chance']:.3g}"
        return text + (f", {ev['cover_bids']} oferta mbuluese" if ev["cover_bids"] else "")
    if code == "shared_owner_cobid" and ev:
        return f"{len(ev['pairs'])} çift kompanish me pronar të përbashkët"
    if code == "buyer_concentration" and ev:
        return f"HHI {ev['hhi']:.2f} ({ev['n_tenders']} tenderë), fituesi #{ev['winner_rank']}"
    if code == "upheld_appeal_same_winner":
        return f"{int(row[f'{code}_obs'])} ankesë e pranuar"
    return None


def _num(v) -> float | None:
    return None if v is None or pd.isna(v) else round(float(v), 4)


def score(
    df: pd.DataFrame,
    appeals: pd.DataFrame,
    bids: pd.DataFrame,
    owners: pd.DataFrame,
    cfg: RiskConfigV2,
) -> pd.DataFrame:
    """Return df with indicators, components, score and reasons (one row per tender).

    Tenders are put in a fixed order (by key) first: the Isolation Forest's subsampling
    depends on row order, and a database returns rows in no guaranteed order. (v1 does
    not do this, so its anomaly component can differ slightly between databases.)
    """
    order = ["key", "tender_id"] if "key" in df.columns else ["tender_id"]
    df = df.sort_values(order).reset_index(drop=True)
    out = compute_indicators(df, appeals, bids, owners, cfg)
    rule, ind_parts = rule_component(out, cfg)
    anomaly, feat_contrib, groups = score_anomalies(out, cfg)

    shares = feat_contrib.div(feat_contrib.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)
    anomaly_parts = shares.mul(cfg.anomaly_weight * anomaly, axis=0)
    rule_parts = ind_parts * cfg.rule_weight

    out["rule_component"] = rule
    out["anomaly_component"] = anomaly
    out["raw_score"] = cfg.rule_weight * rule + cfg.anomaly_weight * anomaly
    out["score"] = normalize_within(out["raw_score"], out["subsector"])
    out["iforest_group"] = groups

    feats = build_features(out)
    reasons = []
    for idx in out.index:
        row = out.loc[idx]
        items = []
        for code in INDICATORS:
            c = float(rule_parts.at[idx, code])
            if c > 0:
                items.append(
                    {
                        "kind": "flag",
                        "code": code,
                        "label": LABELS_SQ[code],
                        "strength": round(float(row[code]), 4),
                        "value": _num(row[f"{code}_obs"]),
                        "threshold": _num(row[f"{code}_thr"]),
                        "display": _display(code, row),
                        "evidence": row[f"{code}_ev"],
                        "contribution": round(c, 4),
                    }
                )
        shap_items = []
        for f in [*FEATURES, "procedure", "other"]:
            c = float(anomaly_parts.at[idx, f])
            if c > 0:
                value = None if f in ("procedure", "other") else float(feats.at[idx, f])
                shap_items.append(
                    {
                        "kind": "feature",
                        "code": f,
                        "label": FEATURE_LABELS_SQ[f],
                        "value": None if value is None else round(value, 4),
                        "display": row["procedure_type"]
                        if f == "procedure"
                        else None
                        if f == "other"
                        else _fmt(f, value),
                        "contribution": round(c, 4),
                    }
                )
        ranked = sorted(items + shap_items, key=lambda x: -x["contribution"])
        top = ranked[: cfg.max_reasons]
        # Every tender keeps its main SHAP reason, also when red flags dominate.
        if shap_items and not any(x["kind"] == "feature" for x in top):
            top.append(max(shap_items, key=lambda x: x["contribution"]))
        if not top:
            top = [
                {
                    "kind": "none",
                    "code": "none",
                    "label": NO_SIGNAL_SQ,
                    "value": None,
                    "contribution": 0.0,
                }
            ]
        reasons.append(top)
    out["reasons"] = reasons
    return out

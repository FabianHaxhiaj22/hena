"""Risk model v3: combine the indicators by family with corroboration, add the Isolation
Forest as in v2, and score on the overall and the within-subsector ranking together.

For each indicator i:   L_i = −ln(1 − weight_i × strength_i)   (v2's additive form)
For each family f:      L_f = Σ L_i over its indicators          (= v2's noisy-OR inside f)
Evidence:               S   = L_context + L_(1) + (1 + c) × (L_(2) + L_(3) + …)
                        where L_(1) ≥ L_(2) ≥ … are the tender-level families, c = 1.0
rule component          = 1 − exp(−S)                            (0 ≤ rule < 1)
raw                     = 0.90 × rule + 0.10 × anomaly           (as in v2)
score                   = percentile among all tenders of
                          ½ × rank_all(raw) + ½ × rank_in_subsector(raw), × 100

With one family only, S is exactly v2's evidence, so a tender with a single kind of
evidence keeps its v2 rule component. Reasons decompose raw exactly: indicator i gets
rule_weight × rule × (its multiplier × L_i) / S, and the anomaly part is split by SHAP as
in v1 and v2.
"""

import numpy as np
import pandas as pd

from app.risk.anomaly import FEATURE_LABELS_SQ, FEATURES, build_features, score_anomalies
from app.risk.score import NO_SIGNAL_SQ, _fmt
from app.risk.v2.score import _display as v2_display
from app.risk.v3.config import CONTEXT_FAMILY, FAMILIES, FAMILY_OF, INDICATORS, RiskConfigV3
from app.risk.v3.indicators import LABELS_SQ, compute_indicators


def rule_component(df: pd.DataFrame, cfg: RiskConfigV3) -> tuple[pd.Series, pd.DataFrame]:
    """Evidence with corroboration across families, and each indicator's exact share."""
    p = pd.DataFrame({c: df[c].astype(float) * cfg.weights[c] for c in INDICATORS})
    logs = -np.log1p(-p.clip(upper=1 - 1e-12))
    fam = pd.DataFrame({f: logs[list(codes)].sum(axis=1) for f, codes in FAMILIES.items()})
    tender_level = [f for f in FAMILIES if f != CONTEXT_FAMILY]
    # Multiplier per family: 1 for the strongest tender-level family (ties: the first in
    # FAMILIES order) and for the context family; 1 + c for every other tender-level one.
    t = fam[tender_level].to_numpy()
    strongest = np.argmax(t, axis=1)
    mult = np.full(t.shape, 1.0 + cfg.corroboration)
    mult[np.arange(len(t)), strongest] = 1.0
    multiplier = pd.DataFrame(mult, index=df.index, columns=tender_level)
    multiplier[CONTEXT_FAMILY] = 1.0
    per_ind = logs.mul(
        pd.DataFrame({c: multiplier[FAMILY_OF[c]] for c in INDICATORS}, index=df.index)
    )
    total = per_ind.sum(axis=1)
    rule = 1.0 - np.exp(-total)
    shares = per_ind.div(total.where(total > 0), axis=0).fillna(0.0)
    return rule, shares.mul(rule, axis=0)


def families_present(df: pd.DataFrame) -> pd.Series:
    """Number of tender-level families with any evidence (for the reasons and tests)."""
    return sum(
        (df[list(codes)].astype(float).sum(axis=1) > 0).astype(int)
        for f, codes in FAMILIES.items()
        if f != CONTEXT_FAMILY
    )


def combined_score(raw: pd.Series, subsector: pd.Series, overall_weight: float) -> pd.Series:
    """Percentile (0–100) among all tenders of the blend of the overall and the
    within-subsector rank of raw; ties share the average rank."""
    overall = raw.rank(pct=True, method="average")
    within = raw.groupby(subsector).rank(pct=True, method="average")
    blend = overall_weight * overall + (1 - overall_weight) * within
    return (blend.rank(pct=True, method="average") * 100).round(1), blend


def _display(code: str, row: pd.Series) -> str | None:
    ev = row.get(f"{code}_ev")
    if code == "bid_rotation" and ev:
        n = len(ev["members"])
        text = (
            f"{n} kompani, {sum(ev['turns'])} fitore me radhë, "
            f"fituesi ndërrohet {ev['alternation'] * 100:.0f}% të herëve"
        )
        if ev["cover_bids"]:
            text += f", {ev['cover_bids']} oferta mbuluese"
        return text + f", p = {ev['p_adjusted']:.2g}"
    return v2_display(code, row)


def _num(v) -> float | None:
    return None if v is None or pd.isna(v) else round(float(v), 4)


def score(
    df: pd.DataFrame,
    appeals: pd.DataFrame,
    bids: pd.DataFrame,
    owners: pd.DataFrame,
    cfg: RiskConfigV3,
) -> pd.DataFrame:
    """Return df with indicators, components, score and reasons (one row per tender).

    Tenders are sorted by key first, as in v2: the Isolation Forest's subsampling depends
    on row order, and a database returns rows in no guaranteed order.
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
    out["score"], out["blend"] = combined_score(
        out["raw_score"], out["subsector"], cfg.overall_weight
    )
    out["families"] = families_present(out)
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
                        "family": FAMILY_OF[code],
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

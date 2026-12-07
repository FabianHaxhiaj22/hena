"""Risk model v3 (no answer key is used anywhere here)."""

import sys
from dataclasses import replace
from datetime import date, timedelta
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import func, select

from app.db import session_factory
from app.models import LabelSource, RedFlag, RiskScore, SubsectorLabel
from app.risk.config import RiskConfig
from app.risk.run import run
from app.risk.v2.config import RiskConfigV2
from app.risk.v2.score import rule_component as v2_rule_component
from app.risk.v3.config import (
    CONTEXT_FAMILY,
    FAMILIES,
    FAMILY_OF,
    INDICATORS,
    RiskConfigV3,
)
from app.risk.v3.indicators import bid_rotation
from app.risk.v3.score import combined_score, families_present, rule_component, score
from app.synthetic_load import load

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, for `synthetic`
from synthetic.generate import generate  # noqa: E402

CFG = RiskConfigV3()
BINARY = [
    "single_bidder",
    "high_bid_ratio",
    "short_deadline",
    "non_open_procedure",
    "split_purchase",
    "upheld_appeal_same_winner",
    "shared_owner_cobid",
]


def evidence(**strengths: float) -> pd.DataFrame:
    """One row per dict entry: indicator strengths, everything else 0."""
    return pd.DataFrame([{c: strengths.get(c, 0.0) for c in INDICATORS}])


def rows(*dicts: dict) -> pd.DataFrame:
    return pd.DataFrame([{c: d.get(c, 0.0) for c in INDICATORS} for d in dicts])


# ------------------------------------------------------------------ versions


def test_v1_and_v2_versions_are_the_frozen_ones():
    # benchmark/freeze.json and benchmark/freeze_v2.json: v1 and v2 must stay reproducible.
    assert RiskConfig().version == "risk-1.0-45d70f63b9"
    assert RiskConfigV2().version == "risk-2.0-a238e5f66b"


def test_v3_version():
    assert CFG.version.startswith("risk-3.0-")
    d = CFG.as_dict()
    assert d["graph_code"] == "graph-1.2" and d["rotation_code"] == "graph-1.3"
    assert replace(CFG, corroboration=0.5).version != CFG.version
    assert replace(CFG, rotation=replace(CFG.rotation, alpha=0.05)).version != CFG.version


def test_every_indicator_is_in_exactly_one_family():
    codes = [c for f in FAMILIES.values() for c in f]
    assert sorted(codes) == sorted(INDICATORS) and len(codes) == len(set(codes))
    assert set(CFG.weights) == set(INDICATORS)
    # v2's weights are kept; only bid rotation (graph 1.3) changes.
    v2 = RiskConfigV2().weights
    assert {c: w for c, w in CFG.weights.items() if c != "bid_rotation"} == {
        c: w for c, w in v2.items() if c != "bid_rotation"
    }
    assert CFG.weights["bid_rotation"] == max(v2.values())


def test_forest_stays_secondary():
    assert CFG.rule_weight + CFG.anomaly_weight == pytest.approx(1.0)
    assert CFG.anomaly_weight == RiskConfigV2().anomaly_weight


# -------------------------------------------------------------- evidence


def L(p: float) -> float:
    return -np.log1p(-p)


def test_one_family_alone_scores_exactly_as_v2():
    v2cfg = RiskConfigV2()
    df = rows(
        {"single_bidder": 1, "high_bid_ratio": 1, "short_deadline": 1},
        {"repeat_winner": 0.6},
        {"split_purchase": 1},
        {"upheld_appeal_institution": 1, "buyer_concentration": 0.4},  # context only
        {"repeat_winner": 0.8, "upheld_appeal_institution": 1},  # one family + context
        {},
    )
    r3, _ = rule_component(df, CFG)
    r2, _ = v2_rule_component(df, v2cfg)
    assert r3.tolist() == pytest.approx(r2.tolist())


def test_a_second_family_counts_double():
    df = evidence(single_bidder=1, split_purchase=1)
    rule, _ = rule_component(df, CFG)
    s = L(0.35) + 2 * L(0.30)  # the stronger family once, the other twice
    assert rule[0] == pytest.approx(1 - np.exp(-s))


def test_indicators_of_one_family_do_not_corroborate_each_other():
    df = evidence(single_bidder=1, high_bid_ratio=1)
    rule, _ = rule_component(df, CFG)
    assert rule[0] == pytest.approx(1 - np.exp(-(L(0.30) + L(0.25))))


def test_context_never_counts_as_corroboration():
    df = evidence(split_purchase=1, upheld_appeal_institution=1, buyer_concentration=1)
    rule, _ = rule_component(df, CFG)
    assert rule[0] == pytest.approx(1 - np.exp(-(L(0.35) + L(0.20) + L(0.15))))


def test_three_families():
    df = evidence(single_bidder=1, split_purchase=1, upheld_appeal_same_winner=1)
    rule, _ = rule_component(df, CFG)
    s = L(0.40) + 2 * L(0.35) + 2 * L(0.30)
    assert rule[0] == pytest.approx(1 - np.exp(-s))


def test_any_two_binary_flags_of_different_families_outrank_the_strongest_single_one():
    strongest = max(CFG.weights.values())
    single, _ = rule_component(evidence(repeat_winner=1.0), CFG)
    assert single[0] == pytest.approx(strongest)
    for a, b in combinations(BINARY, 2):
        if FAMILY_OF[a] == FAMILY_OF[b]:
            continue
        both, _ = rule_component(evidence(**{a: 1, b: 1}), CFG)
        assert both[0] > single[0], (a, b)


def test_parts_add_up_to_the_rule_component():
    rng = np.random.default_rng(3)
    df = pd.DataFrame(
        rng.choice([0.0, 0.0, 0.3, 1.0], size=(200, len(INDICATORS))), columns=INDICATORS
    )
    rule, parts = rule_component(df, CFG)
    assert parts.sum(axis=1).tolist() == pytest.approx(rule.tolist())
    assert (rule < 1).all() and (rule >= 0).all()


def test_more_evidence_never_ranks_lower():
    rng = np.random.default_rng(5)
    base = pd.DataFrame(
        rng.choice([0.0, 0.0, 0.5, 1.0], size=(300, len(INDICATORS))), columns=INDICATORS
    )
    more = base.copy()
    code = rng.choice(INDICATORS, size=len(base))
    for i, c in enumerate(code):
        more.at[i, c] = 1.0
    r1, _ = rule_component(base, CFG)
    r2, _ = rule_component(more, CFG)
    assert (r2 >= r1 - 1e-12).all()


def test_families_present_counts_tender_level_families_only():
    df = rows(
        {"single_bidder": 1, "high_bid_ratio": 1},
        {"single_bidder": 1, "repeat_winner": 0.2, "upheld_appeal_institution": 1},
        {"buyer_concentration": 1},
    )
    assert families_present(df).tolist() == [1, 2, 0]
    assert CONTEXT_FAMILY in FAMILIES


# ----------------------------------------------------------------- score


def test_combined_score_blends_overall_and_subsector_rank():
    raw = pd.Series([0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.05])
    sub = pd.Series(["big"] * 6 + ["small"])
    overall, _ = combined_score(raw, sub, 1.0)
    assert overall.tolist() == (raw.rank(pct=True) * 100).round(1).tolist()
    # The small subsector's only tender has the least evidence of all. Ranked within its
    # subsector alone (v2) it ties at the top with the big subsector's best tender.
    within = raw.groupby(sub).rank(pct=True)
    assert within[6] == within[5] == 1.0
    score_, blend = combined_score(raw, sub, 0.5)
    assert score_[5] == 100.0
    assert score_[6] < score_[5]
    assert blend[6] == pytest.approx(0.5 * (1 / 7) + 0.5 * 1.0)
    assert blend.between(0, 1).all() and score_.between(0, 100).all()


def scenario_tenders() -> pd.DataFrame:
    """A buyer where companies 1 and 2 take turns twelve times, plus outsiders."""
    out = []
    for i in range(12):
        out.append(
            {
                "tender_id": i + 1,
                "institution_id": 1,
                "subsector": "laboratori",
                "winner_id": 1 if i % 2 == 0 else 2,
                "announced_on": date(2021, 1, 1) + timedelta(days=10 * i),
                "winning_bid": 100_000.0,
            }
        )
    for k in range(6):
        out.append(
            {
                "tender_id": 100 + k,
                "institution_id": 1,
                "subsector": "laboratori",
                "winner_id": 50 + k,
                "announced_on": date(2023, 1, 1) + timedelta(days=10 * k),
                "winning_bid": 100_000.0,
            }
        )
    return pd.DataFrame(out)


def test_bid_rotation_indicator_from_graph_13():
    df = scenario_tenders()
    bids = pd.DataFrame([{"tender_id": t, "company_id": c} for t in range(1, 13) for c in (1, 2)])
    out = bid_rotation(df.copy(), bids, CFG)
    turns = out[out["tender_id"] <= 12]
    assert (turns["bid_rotation"] >= 0.5).all()
    assert (out.loc[out["tender_id"] >= 100, "bid_rotation"] == 0).all()
    ev = turns.iloc[0]["bid_rotation_ev"]
    assert ev["members"] == [1, 2] and ev["partner_ids"] == [2]
    assert ev["turns"] == [6, 6] and ev["alternation"] == 1.0 and ev["cover_bids"] == 12
    assert turns.iloc[0]["bid_rotation_thr"] == CFG.rotation.alpha
    assert turns.iloc[0]["bid_rotation_obs"] == pytest.approx(ev["p_adjusted"], rel=1e-3)


# ---------------------------------------------------------------- storage


@pytest.fixture(scope="module")
def small_dataset():
    return generate("risk-v3-test-public-seed", scale=0.03)[0]  # never the answer key


def test_v3_is_stored_next_to_v2(small_dataset):
    v2cfg = replace(RiskConfigV2(), iforest_trees=60)
    v3cfg = replace(CFG, iforest_trees=60)
    with session_factory()() as db:
        load(db, small_dataset)
        n = len(small_dataset["tenders"])
        run(db, v2cfg)
        labels_before = sorted(
            (r.tender_id, r.subsector_code, r.model_version)
            for r in db.scalars(
                select(SubsectorLabel).where(SubsectorLabel.label_source == LabelSource.rule)
            )
        )
        first = run(db, v3cfg)
        versions = set(db.scalars(select(RiskScore.model_version)))
        assert versions == {v2cfg.version, v3cfg.version}
        assert db.scalar(select(func.count()).select_from(RiskScore)) == 2 * n
        assert db.scalar(select(func.count()).select_from(RedFlag)) == 2 * n * len(INDICATORS)
        # v3 does not rewrite the subsector labels (same rules as v2).
        labels_after = sorted(
            (r.tender_id, r.subsector_code, r.model_version)
            for r in db.scalars(
                select(SubsectorLabel).where(SubsectorLabel.label_source == LabelSource.rule)
            )
        )
        assert labels_after == labels_before
        # Re-running v2 keeps v3; re-running v3 replaces only v3, with the same scores.
        run(db, v2cfg)
        assert set(db.scalars(select(RiskScore.model_version))) == versions
        second = run(db, v3cfg)
        assert db.scalar(select(func.count()).select_from(RiskScore)) == 2 * n
        assert first.sort_values("key")["score"].tolist() == (
            second.sort_values("key")["score"].tolist()
        )
        stored = list(db.scalars(select(RiskScore).where(RiskScore.model_version == v3cfg.version)))
        assert all(0 <= s.score <= 100 and s.reasons for s in stored)
        rot = db.scalars(
            select(RedFlag).where(
                RedFlag.flag_code == "bid_rotation", RedFlag.model_version == v3cfg.version
            )
        ).first()
        assert rot is not None and "strength" in rot.evidence


def test_v3_reasons_and_row_order(small_dataset):
    with session_factory()() as db:
        load(db, small_dataset)
        from app.graph.run import load_owners
        from app.risk.run import load_bids, load_frames

        df, appeals = load_frames(db)
        bids, owners = load_bids(db), load_owners(db)
    cfg = replace(CFG, iforest_trees=60)
    one = score(df, appeals, bids, owners, cfg)
    two = score(df.iloc[::-1].reset_index(drop=True), appeals, bids, owners, cfg)
    assert one.set_index("key")["score"].equals(two.set_index("key")["score"])
    # Every reason's contribution is part of raw, and every tender keeps a SHAP reason
    # when the forest contributed.
    for r, raw in zip(one["reasons"], one["raw_score"], strict=True):
        assert sum(x["contribution"] for x in r) <= raw + 1e-3
        assert r
    flagged = one[one["rule_component"] > 0]
    assert all(any(x["kind"] == "flag" for x in r) for r in flagged["reasons"])
    assert one["score"].between(0, 100).all()

"""Scoring logic of the risk model (no answer key is used anywhere here)."""

import sys
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import func, select

from app.db import session_factory
from app.models import RedFlag, RiskScore, SubsectorLabel
from app.risk.anomaly import assign_groups
from app.risk.config import FlagThresholds, RiskConfig
from app.risk.flags import FLAGS, compute_flags
from app.risk.run import run
from app.risk.score import normalize_within, rule_component, score
from app.risk.subsector import classify
from app.synthetic_load import load

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, for `synthetic`
from synthetic.generate import generate  # noqa: E402

T = FlagThresholds()
NO_APPEALS = pd.DataFrame(columns=["tender_id", "institution_id", "decided_on", "upheld"])


def tender(i: int, **kw) -> dict:
    base = {
        "tender_id": i,
        "key": f"T{i}",
        "institution_id": 1,
        "subsector": "laboratori",
        "procedure_type": "open",
        "num_bidders": 4,
        "winning_bid": 500_000.0,
        "ceiling": 600_000.0,
        "announced_on": date(2022, 3, 1),
        "deadline": datetime(2022, 3, 21, 12),
        "winner_id": 100 + i,
    }
    base.update(kw)
    return base


def frame(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ red flags


def test_single_bidder_and_threshold_is_adjustable():
    df = frame([tender(1, num_bidders=1), tender(2, num_bidders=2)])
    out = compute_flags(df, NO_APPEALS, T)
    assert out["single_bidder"].tolist() == [True, False]
    out = compute_flags(df, NO_APPEALS, replace(T, single_bidder_max_bids=2))
    assert out["single_bidder"].tolist() == [True, True]


def test_high_bid_ratio_uses_ceiling_and_threshold():
    df = frame(
        [
            tender(1, winning_bid=595_000.0),
            tender(2, winning_bid=500_000.0),
            tender(3, ceiling=None),
        ]
    )
    out = compute_flags(df, NO_APPEALS, T)
    assert out["high_bid_ratio"].tolist() == [True, False, False]  # missing ceiling: no flag
    assert out.loc[0, "high_bid_ratio_obs"] == pytest.approx(595 / 600)
    out = compute_flags(df, NO_APPEALS, replace(T, high_bid_ratio=0.8))
    assert out["high_bid_ratio"].tolist() == [True, True, False]


def test_short_deadline_is_relative_to_the_procedure_median():
    rows = [tender(i, deadline=datetime(2022, 3, 21)) for i in range(1, 6)]  # 20 days
    rows.append(tender(9, deadline=datetime(2022, 3, 5)))  # 4 days < 0.5 × 20
    rows.append(tender(10, procedure_type="small_value", deadline=datetime(2022, 3, 2)))
    out = compute_flags(frame(rows), NO_APPEALS, T)
    assert out.set_index("tender_id")["short_deadline"].to_dict() == {
        1: False,
        2: False,
        3: False,
        4: False,
        5: False,
        9: True,
        10: False,
    }


def test_deadline_days_with_naive_and_timezone_aware_deadlines():
    from datetime import UTC

    from app.risk.flags import deadline_days

    naive = frame([tender(1, deadline=datetime(2022, 3, 21, 12))])
    aware = frame([tender(1, deadline=datetime(2022, 3, 21, 12, tzinfo=UTC))])
    assert deadline_days(naive).tolist() == deadline_days(aware).tolist() == [20]


def test_repeat_winner_needs_share_and_volume():
    rows = [tender(i, winner_id=7) for i in range(1, 5)] + [tender(i) for i in range(5, 7)]
    out = compute_flags(frame(rows), NO_APPEALS, T)  # 4 of 6 wins = 67% ≥ 50%
    assert out["repeat_winner"].tolist() == [True] * 4 + [False] * 2
    out = compute_flags(frame(rows), NO_APPEALS, replace(T, repeat_winner_share=0.7))
    assert not out["repeat_winner"].any()
    small = compute_flags(frame(rows[:3]), NO_APPEALS, T)  # too few tenders
    assert not small["repeat_winner"].any()


def test_non_open_procedure_list_is_configurable():
    df = frame([tender(1, procedure_type="negotiated_without_notice"), tender(2)])
    assert compute_flags(df, NO_APPEALS, T)["non_open_procedure"].tolist() == [True, False]
    cfg = replace(T, non_open_procedures=("open",))
    assert compute_flags(df, NO_APPEALS, cfg)["non_open_procedure"].tolist() == [False, True]


def test_split_purchase_cluster_just_under_threshold():
    day = date(2023, 5, 1)
    rows = [
        tender(
            i,
            procedure_type="small_value",
            winning_bid=780_000.0,
            ceiling=800_000.0,
            announced_on=day + timedelta(days=5 * i),
            deadline=datetime(2023, 5, 1) + timedelta(days=5 * i + 1),
        )
        for i in range(1, 4)
    ]
    rows.append(
        tender(
            4,
            procedure_type="small_value",
            winning_bid=300_000.0,
            announced_on=day,
            deadline=datetime(2023, 5, 2),
        )
    )
    rows.append(
        tender(
            5,
            procedure_type="small_value",
            winning_bid=790_000.0,
            ceiling=800_000.0,
            announced_on=date(2023, 12, 1),
            deadline=datetime(2023, 12, 2),
        )
    )
    out = compute_flags(frame(rows), NO_APPEALS, T).set_index("tender_id")
    assert out["split_purchase"].to_dict() == {1: True, 2: True, 3: True, 4: False, 5: False}
    stricter = compute_flags(frame(rows), NO_APPEALS, replace(T, split_min_count=4))
    assert not stricter["split_purchase"].any()


def test_upheld_appeal_at_institution_level_with_window():
    rows = [
        tender(1, announced_on=date(2022, 6, 1)),
        tender(2, announced_on=date(2024, 6, 1)),
        tender(3, institution_id=2, announced_on=date(2022, 6, 1)),
    ]
    appeals = pd.DataFrame(
        [
            {"tender_id": 99, "institution_id": 1, "decided_on": date(2022, 3, 1), "upheld": True},
            {"tender_id": 98, "institution_id": 2, "decided_on": date(2022, 3, 1), "upheld": None},
        ]
    )
    out = compute_flags(frame(rows), appeals, T).set_index("tender_id")
    # institution 1 had an upheld appeal 3 months before tender 1, but not within a year of
    # tender 2; institution 2's appeal outcome is unknown (null), which is never upheld.
    assert out["upheld_appeal_institution"].to_dict() == {1: True, 2: False, 3: False}


# ------------------------------------------------------------- combination


def test_rule_component_caps_at_one_and_keeps_proportions():
    df = frame([tender(1)])
    for f in FLAGS:
        df[f] = True
    cfg = RiskConfig()
    total, parts = rule_component(df, cfg)
    assert total.iloc[0] == pytest.approx(1.0)
    raw = sum(cfg.flag_weights.values())
    for f in FLAGS:
        assert parts.loc[0, f] == pytest.approx(cfg.flag_weights[f] / raw)


def test_normalize_within_subsector():
    raw = pd.Series([0.1, 0.5, 0.9, 0.2, 0.2])
    sub = pd.Series(["a", "a", "a", "b", "b"])
    out = normalize_within(raw, sub)
    assert out.tolist() == [pytest.approx(33.3), pytest.approx(66.7), 100.0, 75.0, 75.0]


def test_pooling_of_small_groups():
    df = frame(
        [tender(i, procedure_type="open") for i in range(70)]
        + [tender(100 + i, procedure_type="tickets") for i in range(30)]
        + [tender(200 + i, procedure_type="small_value") for i in range(35)]
        + [tender(300 + i, subsector="onkologjia") for i in range(8)]
    )
    g = assign_groups(df, min_group=60)
    assert set(g[:70]) == {"laboratori|open"}  # big enough on its own
    assert set(g[70:135]) == {"laboratori|*"}  # 30 + 35 small ones pooled = 65
    assert set(g[135:]) == {"*|*"}  # onkologjia too small even pooled


def test_reasons_decompose_the_raw_score():
    rng = np.random.default_rng(1)
    rows = [
        tender(
            i,
            num_bidders=int(rng.integers(1, 8)),
            winning_bid=float(rng.uniform(1e5, 9e5)),
            ceiling=1e6,
            winner_id=int(rng.integers(1, 30)),
        )
        for i in range(150)
    ]
    cfg = replace(RiskConfig(), max_reasons=50, iforest_trees=50)
    out = score(frame(rows), NO_APPEALS, cfg)
    for r in out.itertuples():
        total = sum(x["contribution"] for x in r.reasons)
        assert total == pytest.approx(r.raw_score, abs=2e-3)
    assert out["score"].between(0, 100).all()


def test_an_obvious_outlier_scores_high():
    rng = np.random.default_rng(2)
    rows = [
        tender(
            i,
            num_bidders=int(rng.integers(3, 7)),
            winning_bid=float(rng.uniform(4e5, 5e5)),
            ceiling=6e5,
            winner_id=int(rng.integers(1, 40)),
        )
        for i in range(120)
    ]
    rows.append(
        tender(
            999,
            num_bidders=1,
            winning_bid=599_500.0,
            ceiling=6e5,
            deadline=datetime(2022, 3, 3),
            winner_id=1,
        )
    )
    out = score(frame(rows), NO_APPEALS, replace(RiskConfig(), iforest_trees=100))
    top = out.set_index("tender_id")
    assert top.loc[999, "score"] >= 99
    codes = {x["code"] for x in top.loc[999, "reasons"]}
    assert {"single_bidder", "high_bid_ratio"} & codes


def test_subsector_rules():
    assert classify("Blerje reagentësh për laboratorin biokimik", None) == ("laboratori", "title")
    assert classify("Blerje stentesh koronare", None)[0] == "kardiologjia"
    assert classify("Blerje mallrash", "33652000-5") == ("onkologjia", "cpv")
    assert classify(None, float("nan")) == ("tjeter", "default")


def test_version_changes_with_config():
    a = RiskConfig()
    b = replace(a, flags=replace(a.flags, high_bid_ratio=0.95))
    assert a.version != b.version and a.version == RiskConfig().version


# ----------------------------------------------------------------- end to end


@pytest.fixture(scope="module")
def small_dataset():
    return generate("risk-test-public-seed", scale=0.03)[0]  # never the answer key


def test_run_stores_flags_scores_and_reasons(small_dataset):
    with session_factory()() as db:
        load(db, small_dataset)
        first = run(db, replace(RiskConfig(), iforest_trees=60))
        n = len(small_dataset["tenders"])
        assert db.scalar(select(func.count()).select_from(RiskScore)) == n
        assert db.scalar(select(func.count()).select_from(RedFlag)) == n * len(FLAGS)
        assert db.scalar(select(func.count()).select_from(SubsectorLabel)) == n
        scores = list(db.scalars(select(RiskScore)))
        assert all(0 <= s.score <= 100 and s.reasons for s in scores)
        # Re-running replaces the results and is deterministic.
        second = run(db, replace(RiskConfig(), iforest_trees=60))
        assert db.scalar(select(func.count()).select_from(RiskScore)) == n
        assert first["score"].tolist() == second["score"].tolist()

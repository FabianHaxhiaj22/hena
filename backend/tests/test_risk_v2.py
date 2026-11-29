"""Risk model v2 (no answer key is used anywhere here)."""

import math
import sys
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import func, select

from app.db import session_factory
from app.models import RedFlag, RiskScore
from app.risk.config import RiskConfig
from app.risk.run import run
from app.risk.v2.config import INDICATORS, RiskConfigV2
from app.risk.v2.indicators import (
    buyer_concentration,
    compute_indicators,
    repeat_winner,
    shared_owner_cobid,
    upheld_appeal_same_winner,
)
from app.risk.v2.score import rule_component, score
from app.synthetic_load import load

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, for `synthetic`
from synthetic.generate import generate  # noqa: E402

CFG = RiskConfigV2()
NO_BIDS = pd.DataFrame(columns=["tender_id", "company_id"])
NO_OWNERS = pd.DataFrame(columns=["company_id", "owner_key"])
NO_APPEALS = pd.DataFrame(
    columns=["tender_id", "institution_id", "decided_on", "upheld", "complainant_id"]
)


def tender(i: int, **kw) -> dict:
    base = {
        "tender_id": i,
        "key": f"T{i:04d}",
        "institution_id": 1,
        "subsector": "laboratori",
        "procedure_type": "open",
        "num_bidders": 4,
        "winning_bid": 500_000.0,
        "ceiling": 600_000.0,
        "announced_on": date(2022, 1, 1) + timedelta(days=3 * i),
        "deadline": datetime(2022, 1, 1, 12) + timedelta(days=3 * i + 20),
        "winner_id": 100 + i,
    }
    base.update(kw)
    return base


def frame(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ versions


def test_v1_is_untouched():
    # The frozen v1 (benchmark/freeze.json) must stay reproducible for comparison.
    assert RiskConfig().version == "risk-1.0-45d70f63b9"


def test_v2_version_changes_with_config():
    assert CFG.version.startswith("risk-2.0-") and CFG.version == RiskConfigV2().version
    assert replace(CFG, anomaly_weight=0.05).version != CFG.version
    assert CFG.as_dict()["graph_code"].startswith("graph-1.2")


def test_isolation_forest_cannot_outweigh_one_full_flag():
    assert CFG.rule_weight + CFG.anomaly_weight == pytest.approx(1.0)
    assert CFG.anomaly_weight <= 0.15
    assert CFG.anomaly_weight < CFG.rule_weight * min(CFG.weights.values())
    assert set(CFG.weights) == set(INDICATORS)


# ------------------------------------------------------------- repeat winner


def rw_strength(wins: int, n: int) -> float:
    rows = [tender(i, winner_id=7 if i < wins else 100 + i) for i in range(n)]
    return float(repeat_winner(frame(rows), CFG).loc[0, "repeat_winner"])


def test_repeat_winner_builds_up_with_count_and_share():
    rw = CFG.repeat_winner
    # One win is no repetition, whatever the share.
    assert rw_strength(1, 1) == 0.0
    # At a fixed share of 50%, more wins give more evidence.
    s = [rw_strength(w, 2 * w) for w in (2, 4, 8, 16)]
    assert s == sorted(s) and s[0] > 0
    # At a fixed number of wins, a larger share gives more evidence.
    s = [rw_strength(4, n) for n in (16, 10, 8, 5, 4)]
    assert s == sorted(s)
    # Below the real median top-supplier share there is no evidence.
    assert rw_strength(3, 15) == 0.0  # 20% < 21%
    # The formula, by hand: 4 of 8 (v1's own threshold).
    share_part = (0.5 - rw.share_floor) / (rw.share_full - rw.share_floor)
    count_part = 1 - math.exp(-3 / rw.count_scale)
    assert rw_strength(4, 8) == pytest.approx(share_part * count_part)
    # ... which keeps the contribution close to v1's 0.30 there.
    assert CFG.weights["repeat_winner"] * rw_strength(4, 8) == pytest.approx(0.26, abs=0.02)
    # Full share evidence from the real p95 on.
    assert rw_strength(20, 20) == pytest.approx(1 - math.exp(-19 / rw.count_scale))


def test_repeat_winner_is_per_buyer_and_subsector():
    rows = [tender(i, winner_id=7) for i in range(4)]
    rows += [tender(10 + i, winner_id=7, subsector="tjeter") for i in range(1)]
    rows += [tender(20 + i, winner_id=7, institution_id=2) for i in range(1)]
    out = repeat_winner(frame(rows), CFG).set_index("tender_id")
    assert out.loc[0, "repeat_winner"] > 0
    assert out.loc[10, "repeat_winner"] == 0.0 and out.loc[20, "repeat_winner"] == 0.0
    assert out.loc[0, "repeat_winner_ev"] == {"wins": 4, "cell_tenders": 4, "share": 1.0}


# ------------------------------------------------------------------ appeals


def appeals(rows: list[tuple]) -> pd.DataFrame:
    """rows: (tender_id, institution_id, decided_on, upheld, complainant_id)."""
    return pd.DataFrame(
        rows, columns=["tender_id", "institution_id", "decided_on", "upheld", "complainant_id"]
    )


def test_upheld_appeal_same_winner():
    df = frame([tender(i, winner_id=50 + i) for i in range(5)])
    a = appeals(
        [
            (0, 1, date(2022, 3, 1), True, 99),  # upheld, winner is not the complainant
            (1, 1, date(2022, 3, 1), True, 51),  # upheld, and the complainant won: remedy
            (2, 1, date(2022, 3, 1), None, 99),  # final decision, outcome not stated
            (3, 1, date(2022, 3, 1), False, 99),  # rejected
            (4, 1, date(2022, 3, 1), True, None),  # upheld, complainant unknown
        ]
    )
    out = upheld_appeal_same_winner(df, a).set_index("tender_id")
    assert out["upheld_appeal_same_winner"].to_dict() == {0: 1.0, 1: 0.0, 2: 0.0, 3: 0.0, 4: 1.0}


def test_institution_appeal_flag_counts_only_the_years_history():
    df = frame([tender(0), tender(1, announced_on=date(2022, 12, 1))])
    # Tender 0's own appeal, decided after it was announced.
    a = appeals([(0, 1, date(2022, 2, 1), True, 99)])
    out = compute_indicators(df, a, NO_BIDS, NO_OWNERS, CFG).set_index("tender_id")
    assert out.loc[0, "upheld_appeal_institution"] == 0.0  # v1 fired here (own appeal)
    assert out.loc[0, "upheld_appeal_same_winner"] == 1.0
    assert out.loc[1, "upheld_appeal_institution"] == 1.0  # within the year before


# ---------------------------------------------------------- network signals


def test_bid_rotation_strength_is_the_pair_score():
    # A (1) and B (2) take turns winning 24 tenders at buyer 1; company 3 wins 4 more.
    rows = [tender(k, winner_id=1 if k % 2 else 2) for k in range(1, 25)]
    rows += [tender(k, winner_id=3) for k in range(25, 29)]
    df = frame(rows)
    bids = pd.DataFrame(
        [(k, 1 if k % 2 else 2) for k in range(1, 25)] + [(k, 3) for k in range(25, 29)],
        columns=["tender_id", "company_id"],
    )
    out = compute_indicators(df, NO_APPEALS, bids, NO_OWNERS, CFG).set_index("tender_id")
    s = out["bid_rotation"]
    assert (s.loc[1:24] > 0.375).all() and (s.loc[25:28] == 0).all()
    assert s.loc[1] == pytest.approx(1 - out.loc[1, "bid_rotation_obs"])  # alternation 1
    assert out.loc[1, "bid_rotation_ev"]["partner_id"] == 2
    assert out.loc[2, "bid_rotation_ev"]["partner_id"] == 1


def test_shared_owner_cobid():
    df = frame([tender(0, winner_id=1), tender(1, winner_id=1)])
    bids = pd.DataFrame([(0, 1), (0, 2), (1, 1), (1, 3)], columns=["tender_id", "company_id"])
    owners = pd.DataFrame([(1, "P-1"), (2, "P-1"), (3, "P-9")], columns=["company_id", "owner_key"])
    out = shared_owner_cobid(df, bids, owners).set_index("tender_id")
    assert out["shared_owner_cobid"].to_dict() == {0: 1.0, 1: 0.0}
    assert out.loc[0, "shared_owner_cobid_ev"] == {"pairs": [[1, 2]]}
    assert shared_owner_cobid(df, bids, NO_OWNERS)["shared_owner_cobid"].sum() == 0


def test_buyer_concentration_normalised_and_for_top_suppliers_only():
    cc = CFG.concentration
    # Buyer 1: 12 tenders, 9 to company 7, one each to 8, 9, 10 (all the same value).
    rows = [tender(i, winner_id=7) for i in range(9)]
    rows += [tender(9 + j, winner_id=8 + j) for j in range(3)]
    # Buyer 2: only 5 tenders, all to company 7: too small to judge.
    rows += [tender(20 + i, institution_id=2, winner_id=7) for i in range(5)]
    out = buyer_concentration(frame(rows), CFG).set_index("tender_id")
    hhi = (9 / 12) ** 2 + 3 * (1 / 12) ** 2
    hhi_n = (hhi - 1 / 12) / (1 - 1 / 12)
    assert out.loc[0, "buyer_concentration_obs"] == pytest.approx(hhi_n)
    expected = (hhi_n - cc.hhi_floor) / (1 - cc.hhi_floor)
    assert out.loc[0, "buyer_concentration"] == pytest.approx(expected)
    # Ranks 2 and 3 are top-3 suppliers too; company 10 (rank 4) is not.
    assert out.loc[9, "buyer_concentration"] == pytest.approx(expected)
    assert out.loc[11, "buyer_concentration"] == 0.0
    assert (out.loc[20:24, "buyer_concentration"] == 0).all()


# ----------------------------------------------------------------- combining


def test_noisy_or_combines_and_decomposes_exactly():
    df = pd.DataFrame({c: [0.0, 0.0, 0.0, 0.0] for c in INDICATORS})
    df.loc[1, "single_bidder"] = 1.0
    df.loc[2, ["single_bidder", "split_purchase"]] = 1.0
    df.loc[3, ["single_bidder", "split_purchase", "repeat_winner"]] = [1.0, 1.0, 0.5]
    rule, parts = rule_component(df, CFG)
    w = CFG.weights
    assert rule[0] == 0.0
    assert rule[1] == pytest.approx(w["single_bidder"])
    assert rule[2] == pytest.approx(1 - (1 - w["single_bidder"]) * (1 - w["split_purchase"]))
    assert rule[3] > rule[2]  # more evidence always ranks higher ...
    assert rule.max() < 1.0  # ... and never saturates
    assert np.allclose(parts.sum(axis=1), rule)
    # Shares follow -log(1 - w): the stronger indicator gets the larger part.
    assert parts.loc[2, "split_purchase"] > parts.loc[2, "single_bidder"]


def scenario() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(0)
    rows = []
    for i in range(240):
        rows.append(
            tender(
                i,
                institution_id=1 + i % 6,
                winner_id=int(100 + rng.integers(0, 40)),
                num_bidders=int(rng.integers(1, 7)),
                winning_bid=float(rng.uniform(2e5, 9e5)),
                procedure_type="open" if i % 5 else "negotiated_without_notice",
            )
        )
    df = frame(rows)
    bids = pd.DataFrame(
        [(r["tender_id"], r["winner_id"]) for r in rows], columns=["tender_id", "company_id"]
    )
    a = appeals([(3, 4, date(2022, 2, 1), True, 999)])
    return df, a, bids


def test_score_reasons_and_shap_for_every_tender():
    df, a, bids = scenario()
    cfg = replace(CFG, iforest_trees=50)
    out = score(df, a, bids, NO_OWNERS, cfg)
    assert out["score"].between(0, 100).all()
    assert np.allclose(
        out["raw_score"], cfg.rule_weight * out["rule_component"] + 0.1 * out["anomaly_component"]
    )
    for r in out.itertuples():
        assert r.reasons and len(r.reasons) <= cfg.max_reasons + 1
        kinds = {x["kind"] for x in r.reasons}
        # Every tender with an anomaly part keeps a SHAP (feature) reason.
        if r.anomaly_component > 0:
            assert "feature" in kinds
        assert sum(x["contribution"] for x in r.reasons) <= r.raw_score + 1e-3
    # The tender with an upheld appeal and the same winner says so.
    row = out.set_index("tender_id").loc[3]
    assert any(x["code"] == "upheld_appeal_same_winner" for x in row["reasons"])


def test_score_does_not_depend_on_row_order():
    df, a, bids = scenario()
    cfg = replace(CFG, iforest_trees=50)
    one = score(df, a, bids, NO_OWNERS, cfg).set_index("key")["score"]
    two = score(df.iloc[::-1].reset_index(drop=True), a, bids, NO_OWNERS, cfg)
    assert two.set_index("key")["score"].loc[one.index].tolist() == one.tolist()


# ---------------------------------------------------------------- storage


@pytest.fixture(scope="module")
def small_dataset():
    return generate("risk-test-public-seed", scale=0.03)[0]  # never the answer key


def test_run_v2_stores_indicators_scores_and_reasons(small_dataset):
    with session_factory()() as db:
        load(db, small_dataset)
        cfg = replace(CFG, iforest_trees=60)
        first = run(db, cfg)
        n = len(small_dataset["tenders"])
        assert db.scalar(select(func.count()).select_from(RiskScore)) == n
        assert db.scalar(select(func.count()).select_from(RedFlag)) == n * len(INDICATORS)
        versions = set(db.scalars(select(RiskScore.model_version)))
        assert versions == {cfg.version}
        scores = list(db.scalars(select(RiskScore)))
        assert all(0 <= s.score <= 100 and s.reasons for s in scores)
        rw = db.scalars(select(RedFlag).where(RedFlag.flag_code == "repeat_winner")).first()
        assert rw is not None and "strength" in rw.evidence
        second = run(db, cfg)
        assert first.sort_values("key")["score"].tolist() == (
            second.sort_values("key")["score"].tolist()
        )
        # The default model is v2.
        run(db)
        assert set(db.scalars(select(RiskScore.model_version))) == {RiskConfigV2().version}

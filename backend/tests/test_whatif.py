"""What-if exploration ("Eksploro modelin").

The key checks:
* with the v2 settings, recomputing from the stored values gives exactly the stored v2
  scores (and the API returns v2 unchanged);
* with other weights and thresholds, the result equals what risk model v2 itself gives
  when run with that configuration, without retraining or storing anything;
* the endpoints never write to the risk tables.

Uses a small dataset generated with a public seed (never an answer key).
"""

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import select

from app.db import session_factory
from app.models import RedFlag, RiskScore
from app.risk.run import load_bids, load_frames, load_owners, run
from app.risk.v2.config import INDICATORS, RiskConfigV2
from app.risk.v2.score import score as score_v2
from app.synthetic_load import load
from app.whatif import engine
from tests.conftest import CSRF

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, for `synthetic`
from synthetic.generate import generate  # noqa: E402

# Fewer trees keep the test fast; the forest is the same for every what-if setting.
CFG = replace(RiskConfigV2(), iforest_trees=60)


@pytest.fixture(scope="module")
def stored():
    data = generate("whatif-test-public-seed", scale=0.03)[0]  # the dataset, not the key
    with session_factory()() as db:
        load(db, data)
        run(db, CFG)
        frames = load_frames(db)
        bids, owners = load_bids(db), load_owners(db)
    engine.clear_cache()
    return frames, bids, owners


@pytest.fixture
def base(stored):
    with session_factory()() as db:
        b = engine.load_base(db)
    assert b is not None and b.version == CFG.version
    return b


def model_scores(stored, cfg: RiskConfigV2) -> pd.Series:
    """Run risk model v2 itself with ``cfg``, in memory (nothing stored), by tender id."""
    (df, appeals), bids, owners = stored
    out = score_v2(df, appeals, bids, owners, cfg)
    return out.set_index("tender_id")["score"]


def whatif_scores(base: engine.Base, settings: engine.Settings) -> pd.Series:
    res = engine.recompute(base, settings)
    return pd.Series(res.score, index=base.frame["tender_id"].to_numpy())


def snapshot() -> tuple:
    with session_factory()() as db:
        scores = db.execute(
            select(
                RiskScore.id,
                RiskScore.tender_id,
                RiskScore.score,
                RiskScore.rule_component,
                RiskScore.anomaly_component,
                RiskScore.model_version,
            ).order_by(RiskScore.id)
        ).all()
        flags = db.execute(
            select(
                RedFlag.id, RedFlag.triggered, RedFlag.observed_value, RedFlag.threshold
            ).order_by(RedFlag.id)
        ).all()
    return scores, flags


# --------------------------------------------------------- engine, exactness


def test_v2_settings_reproduce_the_stored_scores_exactly(base):
    df = base.frame
    s = engine.strengths(df, engine.Settings().thresholds)
    for code in INDICATORS:
        assert ((s[code] > 0) == df[f"{code}_on"]).all(), code
    res = engine.recompute(base, engine.Settings())
    assert np.array_equal(res.score, df["score_v2"].to_numpy())
    assert np.array_equal(res.rank, df["rank_v2"].to_numpy())


def test_whatif_equals_running_v2_with_that_configuration(stored, base):
    """New weights, new thresholds and a new forest weight: the same scores as the model."""
    flags = replace(
        CFG.flags,
        high_bid_ratio=0.95,
        short_deadline_fraction=0.3,
        split_min_count=2,
        appeal_min_upheld=2,
        single_bidder_max_bids=2,
    )
    weights = {**CFG.weights, "single_bidder": 0.10, "repeat_winner": 0.80, "bid_rotation": 0.0}
    cfg = replace(
        CFG,
        flags=flags,
        repeat_winner=replace(CFG.repeat_winner, share_floor=0.30),
        concentration=replace(CFG.concentration, hhi_floor=0.40),
        weights=weights,
        rule_weight=0.7,
        anomaly_weight=0.3,
    )
    settings = engine.make_settings(
        weights=weights,
        thresholds={
            "high_bid_ratio": 0.95,
            "short_deadline": 0.3,
            "split_purchase": 2,
            "upheld_appeal_institution": 2,
            "single_bidder": 2,
            "repeat_winner": 0.30,
            "buyer_concentration": 0.40,
        },
        anomaly_weight=0.3,
    )
    expected = model_scores(stored, cfg)
    got = whatif_scores(base, settings)
    assert (got.loc[expected.index] == expected).all()


@pytest.mark.parametrize("floor", [0.10, 0.21, 0.45])
def test_repeat_winner_floor_both_ways(stored, base, floor):
    """The repeat-winner floor can also be lowered: shares and cell sizes are stored."""
    cfg = replace(CFG, repeat_winner=replace(CFG.repeat_winner, share_floor=floor))
    settings = engine.make_settings(thresholds={"repeat_winner": floor})
    expected = model_scores(stored, cfg)
    assert (whatif_scores(base, settings).loc[expected.index] == expected).all()


def test_stricter_rotation_only_removes_the_signal(base):
    df = base.frame
    loose = engine.strengths(df, engine.Settings().thresholds)["bid_rotation"]
    strict = engine.strengths(df, {**engine.Settings().thresholds, "bid_rotation": 0.05})[
        "bid_rotation"
    ]
    assert (strict <= loose).all()
    kept = strict > 0
    assert (strict[kept] == loose[kept]).all()
    assert (df.loc[kept, "bid_rotation_obs"] <= 0.05).all()


def test_count_thresholds_for_appeal_and_shared_owner(base):
    df = base.frame
    t = {**engine.Settings().thresholds, "upheld_appeal_same_winner": 2, "shared_owner_cobid": 2}
    s = engine.strengths(df, t)
    assert (
        (s["upheld_appeal_same_winner"] > 0) == (df["upheld_appeal_same_winner_obs"] >= 2)
    ).all()
    assert ((s["shared_owner_cobid"] > 0) == (df["shared_owner_cobid_obs"] >= 2)).all()


def test_zero_weights_switch_indicators_off(base):
    off = engine.make_settings(weights={c: 0.0 for c in INDICATORS}, anomaly_weight=0.0)
    res = engine.recompute(base, off)
    # Nothing counts any more: every tender ties, so every subsector shares one score.
    for _, g in pd.Series(res.score).groupby(base.frame["subsector"].to_numpy()):
        assert g.nunique() == 1


def test_settings_validation():
    with pytest.raises(ValueError):
        engine.make_settings(weights={"no_such_flag": 0.2})
    with pytest.raises(ValueError):
        engine.make_settings(weights={"single_bidder": 1.5})
    with pytest.raises(ValueError):
        engine.make_settings(thresholds={"non_open_procedure": 1})  # has no threshold
    with pytest.raises(ValueError):
        engine.make_settings(thresholds={"bid_rotation": 0.5})  # only stricter
    with pytest.raises(ValueError):
        engine.make_settings(thresholds={"buyer_concentration": 0.1})  # only stricter
    with pytest.raises(ValueError):
        engine.make_settings(anomaly_weight=-0.1)
    assert engine.make_settings().is_v2()
    assert engine.make_settings(anomaly_weight=0.0).changed() == ["anomaly"]


def test_presets():
    by = {p["code"]: p["settings"] for p in engine.PRESETS}
    assert set(by) == {"v2", "rules_only", "no_network"}
    assert by["v2"].is_v2()
    assert by["rules_only"].anomaly_weight == 0.0
    assert by["rules_only"].changed() == ["anomaly"]
    assert sorted(by["no_network"].changed()) == sorted(engine.NETWORK)
    assert all(by["no_network"].weights[c] == 0.0 for c in engine.NETWORK)


def test_compare_entered_left_and_moves(base):
    out = engine.compare(base, engine.PRESETS[1]["settings"], top_n=20)
    top, left = out["top"], out["left"]
    assert len(top) == 20 and [r["rank"] for r in top] == list(range(1, 21))
    entered = [r for r in top if r["status"] == "entered"]
    assert len(entered) == len(left) == out["summary"]["entered"] == out["summary"]["left"]
    assert all(r["rank_v2"] > 20 for r in entered)
    assert all(r["rank_v2"] <= 20 < r["rank"] for r in left)
    assert all(r["move"] == r["rank_v2"] - r["rank"] for r in top + left)
    assert not out["is_v2"] and out["stored"] is False and out["exploration"] is True
    assert -1.0 <= out["summary"]["spearman"] <= 1.0

    same = engine.compare(base, engine.Settings(), top_n=20)
    assert same["is_v2"] and same["summary"]["spearman"] == 1.0
    assert all(r["status"] == "same" and r["move"] == 0 for r in same["top"])
    assert same["left"] == [] and same["summary"]["scores_changed"] == 0


# ------------------------------------------------------------------- the API


def test_api_needs_login(client):
    assert client.get("/api/whatif/meta").status_code == 401
    assert client.post("/api/whatif/rank", json={}).status_code == 401


def test_api_meta_and_rank(admin_client, base):
    m = admin_client.get("/api/whatif/meta")
    assert m.status_code == 200, m.text
    meta = m.json()
    assert meta["exploration"] is True and meta["stored"] is False
    assert meta["base_version"] == CFG.version
    assert [i["code"] for i in meta["indicators"]] == INDICATORS
    no_thr = [i["code"] for i in meta["indicators"] if i["threshold"] is None]
    assert no_thr == ["non_open_procedure"]
    assert [p["code"] for p in meta["presets"]] == ["v2", "rules_only", "no_network"]
    assert "nuk ndryshojnë" in meta["notice"]

    v2 = admin_client.post("/api/whatif/rank", json={}).json()
    assert v2["is_v2"] and v2["summary"]["entered"] == 0
    with session_factory()() as db:
        top = (
            db.execute(
                select(RiskScore.score)
                .where(RiskScore.model_version == CFG.version)
                .order_by(RiskScore.score.desc())
                .limit(50)
            )
            .scalars()
            .all()
        )
    assert [r["score"] for r in v2["top"]] == top

    rules = admin_client.post("/api/whatif/rank", json={"anomaly_weight": 0}).json()
    assert rules["changed"] == ["anomaly"] and not rules["is_v2"]


def test_api_rejects_bad_settings(admin_client, base):
    bad = [
        {"weights": {"nope": 0.1}},
        {"weights": {"single_bidder": 2}},
        {"thresholds": {"bid_rotation": 0.9}},
        {"anomaly_weight": 1.5},
        {"top_n": 5000},
    ]
    for body in bad:
        assert admin_client.post("/api/whatif/rank", json=body).status_code == 422, body


def test_api_needs_the_csrf_header(admin_client, base):
    admin_client.headers.pop("X-Hena-Request")
    try:
        assert admin_client.post("/api/whatif/rank", json={}).status_code == 403
    finally:
        admin_client.headers.update(CSRF)


def test_exploration_never_writes_to_the_risk_tables(admin_client, base):
    before = snapshot()
    bodies = [
        {},
        {"anomaly_weight": 0},
        {"weights": {"bid_rotation": 0, "shared_owner_cobid": 0, "buyer_concentration": 0}},
        {"thresholds": {"high_bid_ratio": 0.9, "repeat_winner": 0.05}, "anomaly_weight": 1},
    ]
    for body in bodies:
        assert admin_client.post("/api/whatif/rank", json=body).status_code == 200
    assert snapshot() == before


def test_cache_follows_a_new_v2_run(stored, base):
    with session_factory()() as db:
        assert engine.load_base(db) is base  # cached
        run(db, CFG)  # a new run of the same model: new rows
        again = engine.load_base(db)
    assert again is not base
    assert np.array_equal(again.frame["score_v2"], base.frame["score_v2"])

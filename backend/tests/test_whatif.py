"""What-if exploration ("Eksploro modelin"), for risk model v3 (default) and v2.

The key checks, for each model:
* with the frozen settings, recomputing from the stored values gives exactly the stored
  scores (and the API returns them unchanged);
* with other weights, thresholds, corroboration, rank balance and forest weight, the
  result equals what the model itself gives when run with that configuration, without
  retraining or storing anything;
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
from app.graph.turns import strength as turns_strength
from app.models import RedFlag, RiskScore
from app.risk.run import load_bids, load_frames, load_owners, run
from app.risk.v2.config import INDICATORS, RiskConfigV2
from app.risk.v2.score import score as score_v2
from app.risk.v3.config import RiskConfigV3
from app.risk.v3.indicators import bid_rotation as bid_rotation_v3
from app.risk.v3.score import score as score_v3
from app.synthetic_load import load
from app.whatif import engine
from tests.conftest import CSRF
from tests.test_risk_v3 import scenario_tenders

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, for `synthetic`
from synthetic.generate import generate  # noqa: E402

# Fewer trees keep the test fast; the forest is the same for every what-if setting.
CFG2 = replace(RiskConfigV2(), iforest_trees=60)
CFG3 = replace(RiskConfigV3(), iforest_trees=60)
CFG = {"v2": CFG2, "v3": CFG3}
MODEL_SCORE = {"v2": score_v2, "v3": score_v3}


@pytest.fixture(scope="module")
def stored():
    data = generate("whatif-test-public-seed", scale=0.03)[0]  # the dataset, not the key
    with session_factory()() as db:
        load(db, data)
        run(db, CFG2)
        run(db, CFG3)  # stored next to v2
        frames = load_frames(db)
        bids, owners = load_bids(db), load_owners(db)
    engine.clear_cache()
    return frames, bids, owners


def get_base(model: str) -> engine.Base:
    with session_factory()() as db:
        b = engine.load_base(db, model)
    assert b is not None and b.version == CFG[model].version and b.model == model
    return b


@pytest.fixture
def base(stored):
    return get_base("v2")


@pytest.fixture
def base3(stored):
    return get_base("v3")


def model_scores(stored, cfg) -> pd.Series:
    """Run the risk model itself with ``cfg``, in memory (nothing stored), by tender id."""
    (df, appeals), bids, owners = stored
    model = "v3" if isinstance(cfg, RiskConfigV3) else "v2"
    out = MODEL_SCORE[model](df, appeals, bids, owners, cfg)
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


@pytest.mark.parametrize("model", ["v3", "v2"])
def test_frozen_settings_reproduce_every_stored_score_exactly(stored, model):
    b = get_base(model)
    df = b.frame
    s = engine.strengths(df, engine.frozen_settings(model).thresholds, model)
    for code in INDICATORS:
        assert ((s[code] > 0) == df[f"{code}_on"]).all(), code
    res = engine.recompute(b, engine.frozen_settings(model))
    assert len(df) > 50
    assert np.array_equal(res.score, df["score_frozen"].to_numpy())
    assert np.array_equal(res.rank, df["rank_frozen"].to_numpy())


def test_v3_rule_component_is_rebuilt_exactly(base3):
    """Not only the rounded score: the rule component itself, bit for bit."""
    from app.risk.v3.score import rule_component

    df = base3.frame
    s = engine.strengths(df, engine.frozen_settings("v3").thresholds, "v3")
    rule, _ = rule_component(s, CFG3)
    assert np.array_equal(rule.to_numpy(), df["rule_frozen"].to_numpy())


def test_whatif_equals_running_v3_with_that_configuration(stored, base3):
    """New weights, thresholds, corroboration, rank balance and forest weight: the same
    scores as v3 itself run with that configuration."""
    flags = replace(
        CFG3.flags,
        high_bid_ratio=0.95,
        short_deadline_fraction=0.3,
        split_min_count=2,
        appeal_min_upheld=2,
        single_bidder_max_bids=2,
    )
    weights = {**CFG3.weights, "single_bidder": 0.10, "repeat_winner": 0.80, "split_purchase": 0.6}
    cfg = replace(
        CFG3,
        flags=flags,
        repeat_winner=replace(CFG3.repeat_winner, share_floor=0.30),
        concentration=replace(CFG3.concentration, hhi_floor=0.40),
        rotation=replace(CFG3.rotation, alpha=0.004),
        weights=weights,
        corroboration=2.5,
        overall_weight=0.2,
        rule_weight=0.7,
        anomaly_weight=0.3,
    )
    settings = engine.make_settings(
        "v3",
        weights=weights,
        thresholds={
            "high_bid_ratio": 0.95,
            "short_deadline": 0.3,
            "split_purchase": 2,
            "upheld_appeal_institution": 2,
            "single_bidder": 2,
            "repeat_winner": 0.30,
            "buyer_concentration": 0.40,
            "bid_rotation": 0.004,
        },
        anomaly_weight=0.3,
        corroboration=2.5,
        overall_weight=0.2,
    )
    expected = model_scores(stored, cfg)
    got = whatif_scores(base3, settings)
    assert (got.loc[expected.index] == expected).all()


@pytest.mark.parametrize(
    ("corroboration", "overall"), [(0.0, 0.5), (1.0, 0.0), (1.0, 1.0), (3.0, 0.75)]
)
def test_v3_corroboration_and_rank_balance(stored, base3, corroboration, overall):
    cfg = replace(CFG3, corroboration=corroboration, overall_weight=overall)
    settings = engine.make_settings("v3", corroboration=corroboration, overall_weight=overall)
    expected = model_scores(stored, cfg)
    assert (whatif_scores(base3, settings).loc[expected.index] == expected).all()


def test_within_subsector_only_ranks_like_v2s_approach(base3):
    """overall_weight 0: the order is the order of the percentile within the subsector,
    which is how v2 scores (v3's indicators and families otherwise)."""
    preset = {p["code"]: p["settings"] for p in engine.presets("v3")}["within_subsector"]
    res = engine.recompute(base3, preset)
    df = base3.frame
    a = preset.anomaly_weight
    raw = (1 - a) * df["rule_frozen"] + a * df["anomaly"]
    within = raw.groupby(df["subsector"]).rank(pct=True, method="average").to_numpy()
    # Same order: whenever one tender is higher within its subsector, it is not lower here.
    order = np.argsort(-within, kind="stable")
    assert (np.diff(res.score[order]) <= 1e-9).all()


def test_whatif_equals_running_v2_with_that_configuration(stored, base):
    flags = replace(
        CFG2.flags,
        high_bid_ratio=0.95,
        short_deadline_fraction=0.3,
        split_min_count=2,
        appeal_min_upheld=2,
        single_bidder_max_bids=2,
    )
    weights = {**CFG2.weights, "single_bidder": 0.10, "repeat_winner": 0.80, "bid_rotation": 0.0}
    cfg = replace(
        CFG2,
        flags=flags,
        repeat_winner=replace(CFG2.repeat_winner, share_floor=0.30),
        concentration=replace(CFG2.concentration, hhi_floor=0.40),
        weights=weights,
        rule_weight=0.7,
        anomaly_weight=0.3,
    )
    settings = engine.make_settings(
        "v2",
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


@pytest.mark.parametrize("model", ["v3", "v2"])
@pytest.mark.parametrize("floor", [0.10, 0.21, 0.45])
def test_repeat_winner_floor_both_ways(stored, model, floor):
    """The repeat-winner floor can also be lowered: shares and cell sizes are stored."""
    cfg = CFG[model]
    cfg = replace(cfg, repeat_winner=replace(cfg.repeat_winner, share_floor=floor))
    settings = engine.make_settings(model, thresholds={"repeat_winner": floor})
    expected = model_scores(stored, cfg)
    assert (whatif_scores(get_base(model), settings).loc[expected.index] == expected).all()


@pytest.mark.parametrize("alpha", [0.01, 0.005, 1e-3])
def test_v3_stricter_rotation_equals_graph_13_with_that_alpha(alpha):
    """Graph 1.3 run with a stricter alpha gives what the engine rebuilds from the p stored
    at the frozen alpha (the strongest group is always the smallest-p one)."""
    df = scenario_tenders()
    bids = pd.DataFrame([{"tender_id": t, "company_id": c} for t in range(1, 13) for c in (1, 2)])
    frozen = bid_rotation_v3(df.copy(), bids, CFG3)
    stricter = bid_rotation_v3(
        df.copy(), bids, replace(CFG3, rotation=replace(CFG3.rotation, alpha=alpha))
    )
    rebuilt = [
        turns_strength(p, alpha) if pd.notna(p) and p <= alpha else 0.0
        for p in frozen["bid_rotation_obs"]
    ]
    assert np.array_equal(np.array(rebuilt), stricter["bid_rotation"].to_numpy())
    assert (frozen["bid_rotation"] > 0).any()


def test_v3_rotation_strength_in_the_engine(base3):
    df = base3.frame.copy()
    t = engine.frozen_settings("v3").thresholds
    df.loc[df.index[:3], "bid_rotation_obs"] = [1e-6, 0.003, 0.009]
    s = engine.strengths(df, {**t, "bid_rotation": 0.005}, "v3")["bid_rotation"]
    assert s.iloc[0] == 1.0
    assert s.iloc[1] == turns_strength(0.003, 0.005)
    assert s.iloc[2] == 0.0


def test_v2_stricter_rotation_only_removes_the_signal(base):
    df = base.frame
    t = engine.frozen_settings("v2").thresholds
    loose = engine.strengths(df, t, "v2")["bid_rotation"]
    strict = engine.strengths(df, {**t, "bid_rotation": 0.05}, "v2")["bid_rotation"]
    assert (strict <= loose).all()
    kept = strict > 0
    assert (strict[kept] == loose[kept]).all()
    assert (df.loc[kept, "bid_rotation_obs"] <= 0.05).all()


def test_count_thresholds_for_appeal_and_shared_owner(base3):
    df = base3.frame
    t = {
        **engine.frozen_settings("v3").thresholds,
        "upheld_appeal_same_winner": 2,
        "shared_owner_cobid": 2,
    }
    s = engine.strengths(df, t, "v3")
    assert (
        (s["upheld_appeal_same_winner"] > 0) == (df["upheld_appeal_same_winner_obs"] >= 2)
    ).all()
    assert ((s["shared_owner_cobid"] > 0) == (df["shared_owner_cobid_obs"] >= 2)).all()


@pytest.mark.parametrize("model", ["v3", "v2"])
def test_zero_weights_switch_indicators_off(stored, model):
    b = get_base(model)
    off = engine.make_settings(model, weights={c: 0.0 for c in INDICATORS}, anomaly_weight=0.0)
    res = engine.recompute(b, off)
    # Nothing counts any more: every tender of a subsector ties. (Across subsectors, v3's
    # within-subsector half still depends on the subsector's size: average rank of a tie.)
    for _, g in pd.Series(res.score).groupby(b.frame["subsector"].to_numpy()):
        assert g.nunique() == 1


def test_settings_validation():
    for model in ("v3", "v2"):
        with pytest.raises(ValueError):
            engine.make_settings(model, weights={"no_such_flag": 0.2})
        with pytest.raises(ValueError):
            engine.make_settings(model, weights={"single_bidder": 1.5})
        with pytest.raises(ValueError):
            engine.make_settings(model, thresholds={"non_open_procedure": 1})  # no threshold
        with pytest.raises(ValueError):
            engine.make_settings(model, thresholds={"buyer_concentration": 0.1})  # stricter
        with pytest.raises(ValueError):
            engine.make_settings(model, anomaly_weight=-0.1)
        assert engine.make_settings(model).is_frozen()
        assert engine.make_settings(model, anomaly_weight=0.0).changed() == ["anomaly"]
    with pytest.raises(ValueError):
        engine.make_settings("v2", thresholds={"bid_rotation": 0.5})  # only stricter
    with pytest.raises(ValueError):
        engine.make_settings("v3", thresholds={"bid_rotation": 0.02})  # only stricter
    with pytest.raises(ValueError):
        engine.make_settings("v3", corroboration=-1)
    with pytest.raises(ValueError):
        engine.make_settings("v3", overall_weight=1.2)
    with pytest.raises(ValueError):
        engine.make_settings("v2", corroboration=1.0)  # v2 has no families
    with pytest.raises(ValueError):
        engine.make_settings("v1")
    assert engine.make_settings("v3", corroboration=0.0).changed() == ["corroboration"]
    assert engine.make_settings("v3", overall_weight=0.0).changed() == ["overall"]
    assert engine.DEFAULT_MODEL == "v3"


def test_presets():
    by = {p["code"]: p["settings"] for p in engine.presets("v3")}
    assert list(by) == ["v3", "rules_only", "no_network", "within_subsector"]
    labels = [p["label"] for p in engine.presets("v3")]
    assert labels == [
        "Modeli v3 (i ngrirë)",
        "Vetëm rregullat",
        "Pa rrjetin",
        "Vetëm brenda nënsektorit",
    ]
    assert by["v3"].is_frozen()
    assert by["rules_only"].changed() == ["anomaly"]
    assert sorted(by["no_network"].changed()) == sorted(engine.NETWORK)
    assert by["within_subsector"].changed() == ["overall"]
    assert by["within_subsector"].overall_weight == 0.0

    by2 = {p["code"]: p["settings"] for p in engine.presets("v2")}
    assert list(by2) == ["v2", "rules_only", "no_network"]
    assert by2["v2"].is_frozen() and by2["rules_only"].anomaly_weight == 0.0


def test_compare_entered_left_and_moves(base3):
    preset = engine.presets("v3")[1]["settings"]
    out = engine.compare(base3, preset, top_n=20)
    top, left = out["top"], out["left"]
    assert len(top) == 20 and [r["rank"] for r in top] == list(range(1, 21))
    entered = [r for r in top if r["status"] == "entered"]
    assert len(entered) == len(left) == out["summary"]["entered"] == out["summary"]["left"]
    assert all(r["rank_frozen"] > 20 for r in entered)
    assert all(r["rank_frozen"] <= 20 < r["rank"] for r in left)
    assert all(r["move"] == r["rank_frozen"] - r["rank"] for r in top + left)
    assert not out["is_frozen"] and out["stored"] is False and out["exploration"] is True
    assert out["model"] == "v3"
    assert -1.0 <= out["summary"]["spearman"] <= 1.0

    same = engine.compare(base3, engine.frozen_settings("v3"), top_n=20)
    assert same["is_frozen"] and same["summary"]["spearman"] == 1.0
    assert all(r["status"] == "same" and r["move"] == 0 for r in same["top"])
    assert same["left"] == [] and same["summary"]["scores_changed"] == 0


def test_settings_of_another_model_are_refused(base3):
    with pytest.raises(ValueError):
        engine.recompute(base3, engine.frozen_settings("v2"))


# ------------------------------------------------------------------- the API


def test_api_needs_login(client):
    assert client.get("/api/whatif/meta").status_code == 401
    assert client.post("/api/whatif/rank", json={}).status_code == 401


def _stored_top(version: str) -> list[float]:
    with session_factory()() as db:
        return list(
            db.execute(
                select(RiskScore.score)
                .where(RiskScore.model_version == version)
                .order_by(RiskScore.score.desc())
                .limit(50)
            )
            .scalars()
            .all()
        )


def test_api_meta_and_rank_v3_by_default(admin_client, base3):
    m = admin_client.get("/api/whatif/meta")
    assert m.status_code == 200, m.text
    meta = m.json()
    assert meta["exploration"] is True and meta["stored"] is False
    assert meta["model"] == "v3" and meta["base_version"] == CFG3.version
    assert [i["code"] for i in meta["indicators"]] == INDICATORS
    assert all(i["family"] for i in meta["indicators"])
    no_thr = [i["code"] for i in meta["indicators"] if i["threshold"] is None]
    assert no_thr == ["non_open_procedure"]
    rot = next(i for i in meta["indicators"] if i["code"] == "bid_rotation")
    assert rot["threshold"]["max"] == CFG3.rotation.alpha and rot["threshold"]["stricter_only"]
    assert [p["code"] for p in meta["presets"]] == [
        "v3",
        "rules_only",
        "no_network",
        "within_subsector",
    ]
    assert meta["corroboration"]["default"] == 1.0 and meta["overall_weight"]["default"] == 0.5
    assert meta["presets"][3]["overall_weight"] == 0.0
    assert "v3" in meta["notice"] and "nuk ndryshojnë" in meta["notice"]

    v3 = admin_client.post("/api/whatif/rank", json={}).json()
    assert v3["model"] == "v3" and v3["is_frozen"] and v3["summary"]["entered"] == 0
    assert [r["score"] for r in v3["top"]] == _stored_top(CFG3.version)

    within = admin_client.post("/api/whatif/rank", json={"overall_weight": 0}).json()
    assert within["changed"] == ["overall"] and not within["is_frozen"]
    corr = admin_client.post("/api/whatif/rank", json={"corroboration": 0}).json()
    assert corr["changed"] == ["corroboration"]


def test_api_meta_and_rank_v2(admin_client, base):
    meta = admin_client.get("/api/whatif/meta?model=v2").json()
    assert meta["model"] == "v2" and meta["base_version"] == CFG2.version
    assert [p["code"] for p in meta["presets"]] == ["v2", "rules_only", "no_network"]
    assert "corroboration" not in meta and "corroboration" not in meta["presets"][0]
    v2 = admin_client.post("/api/whatif/rank", json={"model": "v2"}).json()
    assert v2["model"] == "v2" and v2["is_frozen"]
    assert [r["score"] for r in v2["top"]] == _stored_top(CFG2.version)
    rules = admin_client.post("/api/whatif/rank", json={"model": "v2", "anomaly_weight": 0}).json()
    assert rules["changed"] == ["anomaly"] and not rules["is_frozen"]


def test_api_rejects_bad_settings(admin_client, base3):
    bad = [
        {"weights": {"nope": 0.1}},
        {"weights": {"single_bidder": 2}},
        {"thresholds": {"bid_rotation": 0.9}},
        {"thresholds": {"bid_rotation": 0.02}},
        {"anomaly_weight": 1.5},
        {"corroboration": 9},
        {"overall_weight": -0.5},
        {"model": "v2", "corroboration": 1.0},
        {"model": "v1"},
        {"top_n": 5000},
    ]
    for body in bad:
        assert admin_client.post("/api/whatif/rank", json=body).status_code == 422, body
    assert admin_client.get("/api/whatif/meta?model=v1").status_code == 422


def test_api_needs_the_csrf_header(admin_client, base3):
    admin_client.headers.pop("X-Hena-Request")
    try:
        assert admin_client.post("/api/whatif/rank", json={}).status_code == 403
    finally:
        admin_client.headers.update(CSRF)


def test_exploration_never_writes_to_the_risk_tables(admin_client, base3):
    before = snapshot()
    bodies = [
        {},
        {"anomaly_weight": 0},
        {"overall_weight": 0},
        {"corroboration": 3, "thresholds": {"bid_rotation": 0.001}},
        {"weights": {"bid_rotation": 0, "shared_owner_cobid": 0, "buyer_concentration": 0}},
        {"thresholds": {"high_bid_ratio": 0.9, "repeat_winner": 0.05}, "anomaly_weight": 1},
        {"model": "v2"},
        {"model": "v2", "anomaly_weight": 0.5},
    ]
    for body in bodies:
        assert admin_client.post("/api/whatif/rank", json=body).status_code == 200, body
    assert snapshot() == before


def test_cache_follows_a_new_run(stored, base3):
    with session_factory()() as db:
        assert engine.load_base(db, "v3") is base3  # cached
        v2 = engine.load_base(db, "v2")
        assert engine.load_base(db, "v3") is base3  # both models cached side by side
        run(db, CFG3)  # a new run of the same model: new rows
        again = engine.load_base(db, "v3")
        assert engine.load_base(db, "v2") is v2
    assert again is not base3
    assert np.array_equal(again.frame["score_frozen"], base3.frame["score_frozen"])

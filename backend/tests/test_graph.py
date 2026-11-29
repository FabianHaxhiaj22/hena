"""Company graph: network, communities, concentration, bid rotation, storage and API.

Uses hand-made tables and a small dataset from a public test seed. Nothing here reads
the benchmark files.
"""

import hashlib
import json
import math
import sys
from dataclasses import replace
from datetime import date, timedelta
from itertools import combinations
from pathlib import Path

import pandas as pd
import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import func, select

from app.db import Base, get_engine, session_factory
from app.graph.concentration import institution_concentration
from app.graph.config import GraphConfig, RotationThresholds
from app.graph.network import build_graph, communities, layout, win_edges
from app.graph.ownership import shared_owner_bidding, sister_pairs
from app.graph.rotation import (
    alternation,
    classify_co_bids,
    p_no_competition,
    p_no_meeting,
    p_one_way,
    rotation_pairs,
)
from app.graph.run import run as run_graph
from app.graph.signals import analyse
from app.models import (
    CompanyOwnerLink,
    NetworkCompanySignal,
    NetworkInstitutionSignal,
    NetworkRotationPair,
    NetworkRun,
    NetworkTenderSignal,
    RedFlag,
    RiskScore,
    Tender,
)
from app.risk.config import RiskConfig
from app.risk.run import run as run_risk
from app.synthetic_load import load

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, for `synthetic`
from synthetic.generate import generate  # noqa: E402

from tests.conftest import login  # noqa: E402

CFG = GraphConfig()
R = RotationThresholds()
D0 = date(2022, 1, 1)


def tenders_frame(rows: list[tuple]) -> pd.DataFrame:
    """rows: (tender_id, institution_id, winner_id, value[, subsector[, day]])."""
    out = []
    for r in rows:
        tid, inst, win, val = r[:4]
        sub = r[4] if len(r) > 4 else "laboratori"
        day = r[5] if len(r) > 5 else tid
        out.append(
            {
                "tender_id": tid,
                "institution_id": inst,
                "winner_id": win,
                "value": float(val),
                "subsector": sub,
                "announced_on": D0 + timedelta(days=day),
            }
        )
    return pd.DataFrame(out)


def bids_frame(pairs: list[tuple[int, int]]) -> pd.DataFrame:
    return pd.DataFrame(pairs, columns=["tender_id", "company_id"])


# ------------------------------------------------------------------- network


def test_win_edges_weighted_by_count_and_value():
    t = tenders_frame([(1, 10, 100, 50), (2, 10, 100, 30), (3, 10, 101, 20), (4, 11, 100, 5)])
    e = win_edges(t)
    rows = {(r.institution_id, r.company_id): (r.wins, r.value) for r in e.itertuples()}
    assert rows == {(10, 100): (2, 80.0), (10, 101): (1, 20.0), (11, 100): (1, 5.0)}
    g = build_graph(e)
    assert g.number_of_nodes() == 4 and g.number_of_edges() == 3
    assert g.edges["i:10", "c:100"] == {"wins": 2, "value": 80.0}
    assert g.nodes["i:10"]["kind"] == "institution" and g.nodes["c:101"]["kind"] == "company"


def two_blocks() -> pd.DataFrame:
    """Buyers 1–3 buy only from companies 10–12; buyers 4–6 only from 20–22."""
    rows, k = [], 0
    for buyers, sellers in (((1, 2, 3), (10, 11, 12)), ((4, 5, 6), (20, 21, 22))):
        for b in buyers:
            for s in sellers:
                for _ in range(2):
                    k += 1
                    rows.append((k, b, s, 100))
    k += 1
    rows.append((k, 3, 20, 100))  # one weak bridge between the blocks
    return tenders_frame(rows)


def test_louvain_finds_the_two_blocks_and_is_repeatable():
    g = build_graph(win_edges(two_blocks()))
    m1, q1 = communities(g, CFG)
    m2, q2 = communities(g, CFG)
    assert m1 == m2 and q1 == q2
    left = {m1[n] for n in ("i:1", "i:2", "c:10", "c:11", "c:12")}
    right = {m1[n] for n in ("i:4", "i:5", "i:6", "c:21", "c:22")}
    assert len(left) == 1 and len(right) == 1 and left != right
    assert len(set(m1.values())) == 2
    assert q1 > 0.3
    # Community 0 is the largest.
    sizes = pd.Series(m1).value_counts()
    assert sizes.index[0] == 0


def test_layout_is_normalised_and_keeps_communities_apart():
    g = build_graph(win_edges(two_blocks()))
    m, _ = communities(g, CFG)
    pos = layout(g, m, seed=1)
    assert set(pos) == set(g.nodes)
    assert all(0 <= x <= 1 and 0 <= y <= 1 for x, y in pos.values())
    assert layout(g, m, seed=1) == pos  # deterministic

    def centre(k):
        pts = [pos[n] for n in pos if m[n] == k]
        return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)

    def spread(k):
        cx, cy = centre(k)
        return max(math.hypot(pos[n][0] - cx, pos[n][1] - cy) for n in pos if m[n] == k)

    (ax, ay), (bx, by) = centre(0), centre(1)
    assert math.hypot(ax - bx, ay - by) > max(spread(0), spread(1))


# ------------------------------------------------------------- concentration


def test_institution_concentration_shares_and_hhi():
    # Buyer 1 spends 60 / 30 / 10 at three suppliers; buyer 2 has one supplier.
    t = tenders_frame([(1, 1, 10, 60), (2, 1, 11, 20), (3, 1, 11, 10), (4, 1, 12, 10)])
    t = pd.concat([t, tenders_frame([(5, 2, 10, 7)])])
    c = institution_concentration(win_edges(t), top_k=2).set_index("institution_id")
    one = c.loc[1]
    assert one["top1_company_id"] == 10
    assert one["top1_share"] == pytest.approx(0.6)
    assert one["topk_share"] == pytest.approx(0.9)
    assert one["hhi"] == pytest.approx(0.36 + 0.09 + 0.01)
    assert one["effective_suppliers"] == pytest.approx(1 / 0.46)
    assert one["top1_share_count"] == pytest.approx(0.5)  # supplier 11 won 2 of 4
    assert one["n_suppliers"] == 3 and one["n_tenders"] == 4
    assert c.loc[2, "hhi"] == pytest.approx(1.0)


# ------------------------------------------------------------------ rotation


def test_p_no_meeting_matches_brute_force():
    n = 7
    items = range(n)
    for a in range(n + 1):
        for b in range(n + 1):
            total = disjoint = 0
            for sa in combinations(items, a):
                for sb in combinations(items, b):
                    total += 1
                    disjoint += not set(sa) & set(sb)
            assert p_no_meeting(n, a, b) == pytest.approx(disjoint / total)
    with pytest.raises(ValueError):
        p_no_meeting(3, 4, 1)


def test_alternation():
    assert alternation([1, 2, 1, 2]) == 1.0
    assert alternation([1, 2, 1]) == 1.0
    assert alternation([1, 1, 2, 2]) == pytest.approx(1 / 3)
    assert alternation([1, 1, 1, 2]) == pytest.approx(1 / 3)
    assert alternation([1, 1, 1]) == 0.0
    # A dominant winner with a few wins by the other is not taking turns.
    lopsided = [2] * 4 + [1] + [2] * 5 + [1] + [2] * 5 + [1] + [2] * 5
    assert alternation(lopsided) == pytest.approx(6 / 21)
    assert alternation(lopsided) < R.min_alternation
    assert alternation([1]) == 0.0


def rotation_case(*, extra_bids: tuple[tuple[int, int], ...] = (), order: str = "ABABABAB"):
    """One buyer, one market. A (1) and B (2) win in the given order (for "ABABABAB",
    A wins tenders 1, 3, 5, 7 and B wins 2, 4, 6, 8); each of their tenders also gets a
    bid from an outsider (9). A third company (3) wins 2 more (9 and 10), with A losing
    both. ``extra_bids`` adds (tender, company) bids."""
    who = {"A": 1, "B": 2}
    rows, bids = [], []
    for k, ch in enumerate(order, start=1):
        rows.append((k, 50, who[ch], 100))
        bids += [(k, who[ch]), (k, 9)]
    for k in (len(order) + 1, len(order) + 2):
        rows.append((k, 50, 3, 100))
        bids += [(k, 3), (k, 1)]  # A loses twice to company 3
    bids += list(extra_bids)
    return tenders_frame(rows), bids_frame(bids)


def pair(df: pd.DataFrame, a: int, b: int) -> pd.Series:
    return df[(df.company_a_id == a) & (df.company_b_id == b)].iloc[0]


def test_p_one_way_is_the_chance_that_even_contests_all_go_one_way():
    assert p_one_way(0) == 1.0 and p_one_way(1) == 1.0
    assert p_one_way(2) == pytest.approx(0.5)
    assert p_one_way(3) == pytest.approx(0.25)
    for k in range(2, 7):  # brute force: k fair coin flips that all land the same way
        same = sum(1 for x in range(2**k) if x in (0, 2**k - 1))
        assert p_one_way(k) == pytest.approx(same / 2**k)


def test_p_no_competition_against_brute_force():
    # Enumerate every pair of subsets and every outcome of the shared tenders.
    for n, a, b in [(6, 2, 3), (7, 3, 3), (8, 4, 2), (5, 5, 1), (6, 0, 2)]:
        hits = total = 0.0
        for sa in combinations(range(n), a):
            for sb in combinations(range(n), b):
                total += 1
                hits += p_one_way(len(set(sa) & set(sb)))
        assert p_no_competition(n, a, b) == pytest.approx(hits / total)
        # Never meeting is part of "no genuine competition".
        assert p_no_competition(n, a, b) >= p_no_meeting(n, a, b) - 1e-12
    with pytest.raises(ValueError):
        p_no_competition(3, 4, 1)


def test_classify_co_bids_by_who_beat_whom():
    winner_of = {1: 1, 2: 1, 3: 2, 4: 7}
    assert classify_co_bids({1, 2}, winner_of, 1, 2) == (0, 2, 0)  # B always loses: cover
    assert classify_co_bids({3}, winner_of, 1, 2) == (0, 1, 0)  # A lost to B once: cover
    assert classify_co_bids({1, 2, 4}, winner_of, 1, 2) == (0, 2, 1)  # 4: a third won
    assert classify_co_bids({1, 3}, winner_of, 1, 2) == (2, 0, 0)  # each beat the other
    assert classify_co_bids(set(), winner_of, 1, 2) == (0, 0, 0)


def big_rotation_case(extra_bids=()):
    """A (1) and B (2) take turns winning 24 tenders at one buyer (A the odd ones, B the
    even ones), each also bid on by an outsider (9); 4 more (25-28) go to company 3."""
    order = "AB" * 12
    who = {"A": 1, "B": 2}
    rows, bids = [], []
    for k, ch in enumerate(order, start=1):
        rows.append((k, 50, who[ch], 100))
        bids += [(k, who[ch]), (k, 9)]
    for k in range(25, 29):
        rows.append((k, 50, 3, 100))
        bids.append((k, 3))
    bids += list(extra_bids)
    return tenders_frame(rows), bids_frame(bids)


def test_rotation_flags_turn_taking_without_genuine_competition():
    t, b = big_rotation_case()
    p = pair(rotation_pairs(t, b, R), 1, 2)
    assert (p.wins_a, p.wins_b, p.cell_tenders) == (12, 12, 28)
    assert (p.bids_a, p.bids_b) == (12, 12)
    assert (p.co_bids_cell, p.co_bids_market, p.contested_bids, p.cover_bids) == (0, 0, 0, 0)
    assert p.alternation == 1.0
    assert p.p_no_meeting == pytest.approx(p_no_meeting(28, 12, 12))
    assert p.p_chance == pytest.approx(p_no_competition(28, 12, 12))
    assert p.p_chance <= R.max_p_chance and p.flagged
    assert p.joint_share == pytest.approx(24 / 28)
    assert p.score == pytest.approx(1 - p.p_chance)
    assert sorted(p.tender_ids) == list(range(1, 25))


def test_small_cell_never_meeting_is_not_enough():
    # 10 tenders, A on 6 and B on 4, never meeting: under independence they would very
    # likely meet only once or a few times, one-directionally, which is no genuine
    # competition either. So "no genuine competition" is likely by chance here.
    t, b = rotation_case()
    p = pair(rotation_pairs(t, b, R), 1, 2)
    assert p.co_bids_cell == 0 and p.alternation == 1.0
    assert p.p_no_meeting < 0.01  # graph 1.1 flagged this pair
    assert p.p_chance == pytest.approx(p_no_competition(10, 6, 4))
    assert p.p_chance > R.max_p_chance and not p.flagged


def test_cover_bids_count_for_rotation():
    # B bids (and loses) on four of A's wins: one-directional, cover bids.
    cover = tuple((k, 2) for k in (1, 3, 5, 7))
    t, b = big_rotation_case(cover)
    p = pair(rotation_pairs(t, b, R), 1, 2)
    assert (p.co_bids_cell, p.contested_bids, p.cover_bids) == (4, 0, 4)
    assert p.bids_b == 16  # cover bids are real participation ...
    assert p.p_chance == pytest.approx(p_no_competition(28, 12, 16))
    assert p.flagged
    # ... which makes "no genuine competition" less likely by chance than without them.
    t0, b0 = big_rotation_case()
    assert p.p_chance < pair(rotation_pairs(t0, b0, R), 1, 2).p_chance
    assert p.score > pair(rotation_pairs(t0, b0, R), 1, 2).score


def test_rotation_not_flagged_when_they_genuinely_compete():
    # B bid on A's tender 1 (A won) and A bid on B's tender 2 (B won): each beat the other.
    t, b = big_rotation_case(((1, 2), (2, 1)))
    p = pair(rotation_pairs(t, b, R), 1, 2)
    assert (p.contested_bids, p.cover_bids) == (2, 0) and not p.flagged
    assert p.score == 0.0  # genuine competition removes the rotation evidence
    assert pair(rotation_pairs(t, b, replace(R, max_contested_bids=2)), 1, 2).flagged


def test_co_bids_won_by_a_third_company_are_neutral():
    # A and B both bid on tender 25, won by company 3: neither beat the other.
    t, b = big_rotation_case(((25, 1), (25, 2)))
    p = pair(rotation_pairs(t, b, R), 1, 2)
    assert (p.co_bids_cell, p.contested_bids, p.cover_bids) == (1, 0, 0)
    assert p.p_chance == pytest.approx(p_no_competition(27, 12, 12))  # left out of the cell
    assert p.flagged


def test_rotation_not_flagged_without_turn_taking():
    t, b = rotation_case(order="AAAABBBB")
    p = pair(rotation_pairs(t, b, R), 1, 2)
    assert p.alternation < R.min_alternation and not p.flagged


def test_rotation_not_flagged_when_never_meeting_is_likely_by_chance():
    # A big buyer: 40 tenders by others; A and B win 2 each and never meet.
    rows = [(k, 50, 1 if k in (1, 3) else 2 if k in (2, 4) else 100 + k, 100) for k in range(1, 45)]
    t = tenders_frame(rows)
    b = bids_frame([(r[0], r[2]) for r in rows])
    p = pair(rotation_pairs(t, b, R), 1, 2)
    assert p.alternation == 1.0 and p.co_bids_cell == 0
    assert p.p_chance > R.max_p_chance and not p.flagged


def test_meeting_at_another_buyer_does_not_count():
    t, b = big_rotation_case()
    # Same market, another buyer: A and B each beat the other there.
    t = pd.concat([t, tenders_frame([(98, 51, 1, 100), (99, 51, 2, 100)])])
    b = pd.concat([b, bids_frame([(98, 1), (98, 2), (99, 1), (99, 2)])])
    p = pair(rotation_pairs(t, b, R), 1, 2)
    assert p.co_bids_market == 2  # kept for information only
    assert p.contested_bids == 0 and p.flagged


def test_analyse_turns_pairs_into_tender_and_company_signals():
    t, b = big_rotation_case()
    res = analyse(t, b, CFG, all_company_ids=[1, 2, 3, 9, 77])
    ts = res.tenders.set_index("tender_id")
    assert ts.loc[1, "rotation_flag"] and ts.loc[1, "rotation_partner_id"] == 2
    assert ts.loc[2, "rotation_partner_id"] == 1
    assert not ts.loc[25, "rotation_flag"]  # won by company 3
    assert ts.loc[1, "evidence"]["alternation"] == 1.0
    assert ts.loc[1, "winner_share_count"] == pytest.approx(12 / 28)
    cs = res.companies.set_index("company_id")
    assert cs.loc[1, "rotation_pairs"] == 1 and cs.loc[3, "rotation_pairs"] == 0
    assert cs.loc[9, "wins"] == 0 and cs.loc[9, "bids"] == 24 and pd.isna(cs.loc[9, "community"])
    assert cs.loc[77, "bids"] == 0  # known company with no activity is still listed
    assert cs.loc[1, "n_co_bidders"] == 1  # met only the outsider 9, never 2 or 3
    assert res.stats["flagged_pairs"] == 1
    assert res.institutions.iloc[0]["rotation_pairs"] == 1


# ------------------------------------------------------------- shared owners


def owners_frame(rows: list[tuple[int, str]]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["company_id", "owner_key"])


def test_sister_pairs_share_at_least_one_owner():
    o = owners_frame([(1, "P-1"), (2, "P-1"), (3, "P-1"), (3, "P-2"), (4, "P-2"), (5, "P-3")])
    assert sister_pairs(o) == {(1, 2), (1, 3), (2, 3), (3, 4)}
    assert sister_pairs(owners_frame([])) == set()


def test_shared_owner_bidding_finds_sisters_in_one_tender():
    part = bids_frame([(1, 1), (1, 2), (1, 9), (2, 1), (2, 9), (3, 3), (3, 4)])
    assert shared_owner_bidding(part, {(1, 2), (3, 4)}) == {1: [[1, 2]], 3: [[3, 4]]}
    assert shared_owner_bidding(part, set()) == {}


def test_analyse_adds_shared_owner_signals():
    t, b = rotation_case()
    o = owners_frame([(1, "P-7"), (9, "P-7"), (2, "P-8"), (3, "P-9")])
    res = analyse(t, b, CFG, all_company_ids=[1, 2, 3, 9], owners=o)
    ts = res.tenders.set_index("tender_id")
    # 1 and 9 are sisters. 9 bids in all of tenders 1–8; 1 bids in those it won (1, 3, 5, 7).
    assert ts.loc[1, "shared_owner_cobid"] and ts.loc[1, "shared_owner_pairs"] == [[1, 9]]
    assert not ts.loc[2, "shared_owner_cobid"]  # won by 2; 9 bid, but its sister 1 did not
    assert pd.isna(ts.loc[2, "shared_owner_pairs"]) or ts.loc[2, "shared_owner_pairs"] is None
    assert not ts.loc[9, "shared_owner_cobid"]  # bidders 3 and 1: not sisters
    cs = res.companies.set_index("company_id")
    assert cs.loc[1, "shared_owner_companies"] == 1 and cs.loc[2, "shared_owner_companies"] == 0
    assert cs.loc[9, "shared_owner_cobids"] == cs.loc[1, "shared_owner_cobids"] == 4
    assert res.stats["shared_owner_pairs"] == 1
    assert res.stats["shared_owner_cobid_tenders"] == 4
    # 9 never won, but its sister 1 did: 9 is drawn next to 1, in 1's community.
    assert cs.loc[9, "wins"] == 0 and cs.loc[9, "community"] == cs.loc[1, "community"]
    assert abs(cs.loc[9, "layout_x"] - cs.loc[1, "layout_x"]) <= 0.02
    assert pd.isna(cs.loc[3, "layout_x"]) is False and res.stats["companies_placed_by_owner"] == 1
    # Without owner data everything stays empty.
    none = analyse(t, b, CFG)
    assert not none.tenders["shared_owner_cobid"].any() and none.stats["shared_owner_pairs"] == 0


def test_version_changes_with_config():
    assert GraphConfig().version == GraphConfig().version
    assert GraphConfig().version.startswith("graph-1.2-")
    changed = GraphConfig(rotation=replace(R, min_wins_each=3))
    assert changed.version != GraphConfig().version


# --------------------------------------------------------- storage (database)


def _risk_snapshot(db) -> str:
    rows = db.execute(
        select(
            RiskScore.tender_id,
            RiskScore.score,
            RiskScore.rule_component,
            RiskScore.anomaly_component,
            RiskScore.reasons,
            RiskScore.model_version,
        ).order_by(RiskScore.tender_id)
    ).all()
    flags = db.execute(
        select(RedFlag.tender_id, RedFlag.flag_code, RedFlag.triggered).order_by(
            RedFlag.tender_id, RedFlag.flag_code
        )
    ).all()
    blob = json.dumps([[list(r) for r in rows], [list(f) for f in flags]], default=str)
    return hashlib.sha256(blob.encode()).hexdigest()


@pytest.fixture(scope="module")
def small_dataset():
    return generate("graph-test-public-seed", scale=0.03)[0]  # never the benchmark seed


@pytest.fixture(scope="module")
def graph_db(small_dataset):
    with session_factory()() as db:
        load(db, small_dataset)
        run_risk(db, replace(RiskConfig(), iforest_trees=40))
        before = _risk_snapshot(db)
        res = run_graph(db)
        after = _risk_snapshot(db)
    return {"before": before, "after": after, "res": res, "data": small_dataset}


def _count(db, model) -> int:
    return db.scalar(select(func.count()).select_from(model)) or 0


def test_run_stores_signals_and_leaves_v1_scores_alone(graph_db):
    assert graph_db["before"] == graph_db["after"]  # v1 risk scores and flags unchanged
    data = graph_db["data"]
    with session_factory()() as db:
        assert _count(db, NetworkTenderSignal) == len(data["tenders"])
        assert _count(db, NetworkCompanySignal) == len(data["companies"])
        assert _count(db, NetworkInstitutionSignal) == db.scalar(
            select(func.count(func.distinct(Tender.institution_id)))
        )
        assert _count(db, NetworkRun) == 1
        assert _count(db, NetworkRotationPair) == len(graph_db["res"].pairs)
        run = db.scalars(select(NetworkRun)).one()
        assert run.model_version == GraphConfig().version
        assert run.stats["communities"] >= 2
        # v2 synthetic data: every owner code of every company became one link
        n_codes = sum(len(c["owners"]) for c in data["companies"])
        assert run.stats["owner_links"] == n_codes == _count(db, CompanyOwnerLink)
        assert run.stats["shared_owner_pairs"] >= 1
        # every company that won something has a community and a position
        winners = db.scalars(
            select(NetworkCompanySignal).where(NetworkCompanySignal.wins > 0)
        ).all()
        assert winners and all(s.community is not None and s.layout_x is not None for s in winners)


def test_rerun_replaces_results_deterministically(graph_db):
    with session_factory()() as db:
        first = sorted(
            db.execute(
                select(NetworkCompanySignal.company_id, NetworkCompanySignal.community)
            ).all()
        )
        run_graph(db)
        second = sorted(
            db.execute(
                select(NetworkCompanySignal.company_id, NetworkCompanySignal.community)
            ).all()
        )
        assert first == second
        assert _count(db, NetworkRun) == 1
        assert _risk_snapshot(db) == graph_db["before"]


def test_reloading_the_dataset_clears_graph_results(graph_db):
    with session_factory()() as db:
        load(db, graph_db["data"])
        for model in (
            NetworkTenderSignal,
            NetworkCompanySignal,
            NetworkInstitutionSignal,
            NetworkRotationPair,
            NetworkRun,
        ):
            assert _count(db, model) == 0, model.__tablename__
        run_risk(db, replace(RiskConfig(), iforest_trees=40))
        run_graph(db)  # leave results for the API tests


def test_migration_matches_the_network_models():
    with get_engine().connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    network = [d for d in diff if "network_" in repr(d)]
    assert network == []


# ----------------------------------------------------------------------- API


def test_network_api_requires_login(client):
    for path in (
        "/api/network/summary",
        "/api/network/graph",
        "/api/network/rotation",
        "/api/network/concentration",
        "/api/network/companies/1",
        "/api/network/institutions/1",
        "/api/network/tenders/1",
    ):
        assert client.get(path).status_code == 401, path


def test_network_api(admin_client, graph_db):
    c = admin_client
    s = c.get("/api/network/summary").json()
    assert s["computed"] and s["model_version"] == GraphConfig().version
    assert s["owner_data"]["available"] is True and s["owner_data"]["note"] is None

    g = c.get("/api/network/graph").json()
    kinds = {n["kind"] for n in g["nodes"]}
    assert kinds == {"institution", "company"}
    ids = {n["id"] for n in g["nodes"]}
    assert g["edges"] and all(e["source"] in ids and e["target"] in ids for e in g["edges"])
    assert all(0 <= n["x"] <= 1 and 0 <= n["y"] <= 1 for n in g["nodes"])
    assert sum(cm["size"] for cm in g["communities"]) == len(g["nodes"])
    with session_factory()() as db:
        assert sum(e["wins"] for e in g["edges"]) == _count(db, Tender)

    comp = next(n for n in g["nodes"] if n["kind"] == "company")
    d = c.get(f"/api/network/companies/{comp['entity_id']}").json()
    assert d["name"] == comp["name"] and d["signals"]["community"] == comp["community"]
    assert d["buyers"] and all(0 < b["share"] <= 1 for b in d["buyers"])
    assert d["owner_data"]["available"] is True
    assert "shared_owner_with" in d

    inst = next(n for n in g["nodes"] if n["kind"] == "institution")
    d = c.get(f"/api/network/institutions/{inst['entity_id']}").json()
    assert d["name"] == inst["name"] and 0 < d["signals"]["hhi"] <= 1
    assert d["suppliers"] and sum(x["share"] for x in d["suppliers"]) <= 1.0001

    conc = c.get("/api/network/concentration?limit=5").json()
    assert len(conc) <= 5
    assert [x["hhi"] for x in conc] == sorted((x["hhi"] for x in conc), reverse=True)

    all_pairs = c.get("/api/network/rotation?flagged_only=false&limit=500").json()
    t = RotationThresholds()

    def failed(p):
        return (
            (p["contested_bids"] > t.max_contested_bids)
            + (p["alternation"] < t.min_alternation)
            + (p["p_chance"] > t.max_p_chance)
        )

    # flagged first, then the nearest misses, each by score
    keys = [(not p["flagged"], failed(p), -p["score"]) for p in all_pairs]
    assert all_pairs and keys == sorted(keys)
    flagged = c.get("/api/network/rotation").json()
    assert all(p["flagged"] and p["contested_bids"] == 0 for p in flagged)

    with session_factory()() as db:
        tid = db.scalar(select(Tender.id).limit(1))
    t = c.get(f"/api/network/tenders/{tid}").json()
    assert t["tender_id"] == tid and isinstance(t["rotation_flag"], bool)

    assert c.get("/api/network/companies/999999").status_code == 404
    assert c.get("/api/network/institutions/999999").status_code == 404
    assert c.get("/api/network/tenders/999999").status_code == 404


def test_viewer_can_read_the_network(admin_client, graph_db):
    r = admin_client.post(
        "/api/users", json={"username": "lexuesi", "display_name": None, "role": "viewer"}
    )
    assert r.status_code == 201, r.text
    pw = r.json()["password"]
    admin_client.post("/api/auth/logout")
    assert login(admin_client, "lexuesi", pw).status_code == 200
    admin_client.post(
        "/api/auth/change-password",
        json={"current_password": pw, "new_password": "Lexues-I-Ri-2024!"},
    )
    assert admin_client.get("/api/network/graph").status_code == 200


def test_network_api_shared_owners_without_exposing_owner_codes(admin_client, graph_db):
    c = admin_client
    g = c.get("/api/network/graph")
    assert g.status_code == 200
    body = g.json()
    ids = {n["id"] for n in body["nodes"]}
    assert body["owner_edges"]
    assert all(e["source"] in ids and e["target"] in ids for e in body["owner_edges"])
    assert '"P-' not in g.text  # owner codes never leave the database
    # Every sister pair in which at least one company won something is drawn (and pairs
    # of two non-winners placed next to a third, winning sister), nothing else.
    with session_factory()() as db:
        won = set(db.scalars(select(Tender.winner_company_id)))
        links = db.execute(select(CompanyOwnerLink.company_id, CompanyOwnerLink.owner_key)).all()
    pairs = sister_pairs(pd.DataFrame(links, columns=["company_id", "owner_key"]))
    expected = {(f"c:{x}", f"c:{y}") for x, y in pairs if x in won or y in won}
    drawn = {(e["source"], e["target"]) for e in body["owner_edges"]}
    assert expected <= drawn <= {(f"c:{x}", f"c:{y}") for x, y in pairs}

    a = int(body["owner_edges"][0]["source"][2:])
    b = int(body["owner_edges"][0]["target"][2:])
    r = c.get(f"/api/network/companies/{a}")
    d = r.json()
    assert b in {x["id"] for x in d["shared_owner_with"]}
    assert d["signals"]["shared_owner_companies"] == len(d["shared_owner_with"])
    assert '"P-' not in r.text

    # Every tender flagged for sister bidding names a pair that really are sisters.
    with session_factory()() as db:
        flagged = db.scalars(
            select(NetworkTenderSignal).where(NetworkTenderSignal.shared_owner_cobid.is_(True))
        ).all()
        sisters = {
            (x, y)
            for x, y in sister_pairs(
                pd.DataFrame(
                    db.execute(
                        select(CompanyOwnerLink.company_id, CompanyOwnerLink.owner_key)
                    ).all(),
                    columns=["company_id", "owner_key"],
                )
            )
        }
    assert flagged
    for s in flagged:
        assert all(tuple(p) in sisters for p in s.shared_owner_pairs)
        t = c.get(f"/api/network/tenders/{s.tender_id}").json()
        assert t["shared_owner_cobid"] is True and t["shared_owner_pairs"] == s.shared_owner_pairs

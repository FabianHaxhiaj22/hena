"""Institution trends ("Si ka ndryshuar") and the leaderboard's sparkline and filter.

* The rule: a year is marked only when it has enough tenders, compared with enough earlier
  years, and clearly above them; small years are never marked and never part of a baseline.
* The yearly numbers equal an independent count from the database and the profile page's
  own "by year", and the top supplier's share uses the company graph's definition.
* The leaderboard's sparkline equals the institution page, and "Me rritje të dukshme"
  keeps exactly the institutions with a recent marked year.
* Read-only.

Uses a small dataset generated with a public seed (never an answer key), plus one
hand-made institution whose jump is known in advance.
"""

import sys
from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.db import session_factory
from app.explore import trends
from app.explore.levels import risk_version
from app.graph.run import run as run_graph
from app.models import (
    Company,
    Dataset,
    Institution,
    NetworkInstitutionSignal,
    NetworkTenderSignal,
    RedFlag,
    RiskScore,
    SubsectorLabel,
    Tender,
)
from app.risk.run import run as run_risk
from app.synthetic_load import load

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, for `synthetic`
from synthetic.generate import generate  # noqa: E402

HAND_MADE = "Institucioni Sintetik i Trendit"


def _row(year: int, tenders: int, **values) -> dict:
    base = {"avg_score": None, "single_bid_share": None, "top1_share": None, "top1_id": None}
    return {"year": year, "tenders": tenders, **base, **values}


# ------------------------------------------------------------------ the rule (no database)


def _series(scores: list[float], tenders: int = 10) -> list[dict]:
    return [_row(2013 + k, tenders, avg_score=s) for k, s in enumerate(scores)]


def test_a_clear_jump_above_the_earlier_years_is_marked():
    rows = trends.mark(_series([48, 50, 52, 49, 75]))
    assert rows[-1]["jumps"] == ["avg_score"]
    u = rows[-1]["usual"]["avg_score"]
    assert u["years"] == 4 and u["mean"] == pytest.approx(49.75)
    assert u["threshold"] == pytest.approx(49.75 + max(2 * u["sd"], 10))
    assert all(r["jumps"] == [] for r in rows[:-1])


def test_the_minimum_gap_stops_a_flat_history_from_marking_a_small_change():
    # sd = 0, so "2 sd" alone would mark 51; the 10-point floor does not.
    rows = trends.mark(_series([50, 50, 50, 51, 61]))
    assert rows[3]["jumps"] == [] and rows[4]["jumps"] == ["avg_score"]
    # baseline 50, 50, 50, 51: mean 50.25, sd 0.5, so the floor sets the threshold
    assert rows[4]["usual"]["avg_score"]["threshold"] == pytest.approx(60.25)


def test_exactly_at_the_threshold_is_not_marked():
    rows = trends.mark(_series([50, 50, 50, 60]))
    assert rows[-1]["usual"]["avg_score"]["threshold"] == 60
    assert rows[-1]["jumps"] == []


def test_needs_enough_earlier_years():
    rows = trends.mark(_series([50, 50, 95]))  # only two earlier years
    assert rows[-1]["usual"]["avg_score"] is None and rows[-1]["jumps"] == []


def test_small_years_are_never_marked_and_never_in_a_baseline():
    rows = [
        _row(2013, 10, avg_score=50),
        _row(2014, 2, avg_score=99),  # small: no baseline, no mark
        _row(2015, 10, avg_score=50),
        _row(2016, 10, avg_score=50),
        _row(2017, trends.MIN_TENDERS - 1, avg_score=95),  # small: shown, not marked
        _row(2018, trends.MIN_TENDERS, avg_score=95),  # just enough: marked
    ]
    trends.mark(rows)
    assert [r["enough"] for r in rows] == [True, False, True, True, False, True]
    assert rows[4]["jumps"] == [] and rows[5]["jumps"] == ["avg_score"]
    assert rows[5]["usual"]["avg_score"]["mean"] == 50  # 2014 and 2017 left out
    assert rows[5]["usual"]["avg_score"]["years"] == 3


def test_only_earlier_years_count():
    early = trends.mark(_series([50, 51, 49, 80]))
    later = trends.mark(_series([50, 51, 49, 80, 10, 95, 5]))
    assert early[3]["jumps"] == later[3]["jumps"] == ["avg_score"]
    assert early[3]["usual"] == later[3]["usual"]


def test_every_metric_uses_its_own_floor():
    rows = [_row(2013 + k, 10, single_bid_share=0.2, top1_share=0.3) for k in range(3)]
    rows.append(_row(2016, 10, single_bid_share=0.29, top1_share=0.41))
    rows.append(_row(2017, 30, single_bid_share=0.40, top1_share=0.39))
    trends.mark(rows)
    assert rows[3]["jumps"] == ["top1_share"]  # +0.11 top supplier; +0.09 single-bid is not
    # 2017: tenders 10, 10, 10, 10 → 30 (floor 5) and single-bid 0.40 (threshold ≈ 0.32);
    # top supplier 0.39 is now below its threshold (≈ 0.44)
    assert set(rows[4]["jumps"]) == {"tenders", "single_bid_share"}


def test_top_share_follows_the_graph():
    assert trends.top_share({}, {}) == (None, None)
    assert trends.top_share({1: 30.0, 2: 70.0}, {1: 3, 2: 1}) == (2, 0.7)
    # no values recorded: by count; ties go to more wins, then the lower id
    assert trends.top_share({1: 0.0, 2: 0.0}, {1: 1, 2: 3}) == (2, 0.75)
    assert trends.top_share({5: 10.0, 3: 10.0}, {5: 1, 3: 1}) == (3, 0.5)


def test_recent_window():
    assert trends.recent_from([]) is None
    assert trends.recent_from(list(range(2013, 2026))) == 2026 - trends.RECENT_YEARS
    rows = [{"year": 2022, "jumps": ["tenders"]}, {"year": 2024, "jumps": ["avg_score"]}]
    assert trends.recent_jumps(rows, 2023) == [{"year": 2024, "metric": "avg_score"}]


# ------------------------------------------------------------------ the API


@pytest.fixture(scope="module")
def data():
    dataset, _ = generate("trends-test-public-seed", scale=0.03)  # never the benchmark seed
    with session_factory()() as db:
        load(db, dataset)
        run_graph(db)
        run_risk(db)
        version = risk_version(db)
        last = int(db.scalar(select(func.max(func.extract("year", Tender.announced_on)))))
        # A hand-made institution: four ordinary years, one small year that would look
        # alarming, then a clear single-bid jump in the last year of the data.
        inst = Institution(dataset=Dataset.demo, name=HAND_MADE, name_normalized="trend")
        db.add(inst)
        winner = db.scalars(select(Company).order_by(Company.id).limit(1)).first()
        db.flush()
        plan = [(last - 5 + k, 6, 3) for k in range(4)] + [(last - 1, 2, 1), (last, 6, 1)]
        n = 0
        for year, count, bidders in plan:
            for _ in range(count):
                n += 1
                t = Tender(
                    dataset=Dataset.demo,
                    source_tender_id=f"SIN-T-TREND-{n:03d}",
                    title="Furnizim me material mjekësor",
                    institution_id=inst.id,
                    announced_on=date(year, 3, 1),
                    num_bidders=bidders,
                    winner_company_id=winner.id,
                    winning_bid=Decimal("1000"),
                    ceiling_value=Decimal("1200"),
                )
                db.add(t)
                db.flush()
                db.add(
                    RiskScore(
                        tender_id=t.id,
                        score=50,
                        model_version=version,
                        subsector_code="tjeter",
                        computed_at=datetime.now(UTC),
                    )
                )
        db.commit()
        return {"version": version, "last": last, "hand_made": inst.id}


def test_trends_need_login(client, data):
    assert client.get(f"/api/institutions/{data['hand_made']}/trends").status_code == 401


def test_the_hand_made_jump(admin_client, data):
    r = admin_client.get(f"/api/institutions/{data['hand_made']}/trends")
    assert r.status_code == 200, r.text
    body = r.json()
    last = data["last"]
    by = {y["year"]: y for y in body["years"]}
    assert by[last]["jumps"] == ["single_bid_share"] and by[last]["enough"]
    assert by[last]["usual"]["single_bid_share"]["years"] == 4
    assert by[last - 1]["tenders"] == 2 and not by[last - 1]["enough"]
    assert by[last - 1]["single_bid_share"] == 1 and by[last - 1]["jumps"] == []
    assert body["recent_jumps"] == [{"year": last, "metric": "single_bid_share"}]
    assert body["rule"]["min_tenders"] == trends.MIN_TENDERS
    assert by[last]["top1"]["name"] and by[last]["top1_share"] == 1
    assert admin_client.get("/api/institutions/999999/trends").status_code == 404


def test_yearly_numbers_equal_the_database(admin_client, data):
    with session_factory()() as db:
        tenders = db.execute(
            select(
                Tender.id,
                Tender.institution_id,
                Tender.announced_on,
                Tender.num_bidders,
                Tender.winner_company_id,
                Tender.winning_bid,
            ).where(Tender.dataset == Dataset.demo)
        ).all()
        scores = dict(
            db.execute(
                select(RiskScore.tender_id, RiskScore.score).where(
                    RiskScore.model_version == data["version"]
                )
            ).all()
        )
    groups = defaultdict(list)
    for t in tenders:
        groups[(t.institution_id, t.announced_on.year)].append(t)
    board = admin_client.get("/api/institutions").json()["items"]
    first, last = min(y for _, y in groups), max(y for _, y in groups)
    for inst in board[:8] + [x for x in board if x["id"] == data["hand_made"]]:
        body = admin_client.get(f"/api/institutions/{inst['id']}/trends").json()
        assert [y["year"] for y in body["years"]] == list(range(first, last + 1))
        detail = admin_client.get(f"/api/institutions/{inst['id']}").json()
        profile = {y["year"]: y for y in detail["by_year"]}
        for y in body["years"]:
            ts = groups.get((inst["id"], y["year"]), [])
            assert y["tenders"] == len(ts)
            assert y["enough"] == (len(ts) >= trends.MIN_TENDERS)
            if not ts:
                assert y["avg_score"] is None and y["jumps"] == []
                continue
            single = sum(1 for t in ts if t.num_bidders == 1) / len(ts)
            assert y["single_bid_share"] == pytest.approx(single, abs=1e-4)
            s = [scores[t.id] for t in ts if t.id in scores]
            assert y["avg_score"] == pytest.approx(sum(s) / len(s), abs=0.051)
            # same numbers as the profile page's own "by year"
            p = profile[y["year"]]
            assert (y["tenders"], y["avg_score"]) == (p["tenders"], p["avg_score"])
            assert y["single_bid_share"] == p["single_bid_share"]
            won = defaultdict(float)
            for t in ts:
                if t.winner_company_id:
                    won[t.winner_company_id] += float(t.winning_bid or 0)
            if won and sum(won.values()) > 0:
                assert y["top1_share"] == pytest.approx(
                    max(won.values()) / sum(won.values()), abs=1e-4
                )


def test_all_years_pooled_give_the_graphs_top_supplier_share(data):
    with session_factory()() as db:
        rows = db.execute(
            select(
                Tender.institution_id,
                Tender.winner_company_id,
                func.count(Tender.id),
                func.coalesce(func.sum(Tender.winning_bid), 0),
            )
            .where(Tender.dataset == Dataset.demo, Tender.winner_company_id.is_not(None))
            .group_by(Tender.institution_id, Tender.winner_company_id)
        ).all()
        stored = {
            s.institution_id: (s.top1_company_id, s.top1_share)
            for s in db.scalars(select(NetworkInstitutionSignal))
        }
    values, wins = defaultdict(dict), defaultdict(dict)
    for iid, cid, n, v in rows:
        values[iid][cid], wins[iid][cid] = float(v), int(n)
    checked = 0
    for iid, (top, share) in stored.items():
        mine = trends.top_share(values[iid], wins[iid])
        assert mine[0] == top and mine[1] == pytest.approx(share, abs=1e-9)
        checked += 1
    assert checked > 5


def test_leaderboard_sparkline_and_filter(admin_client, data):
    body = admin_client.get("/api/institutions").json()
    assert body["recent_from"] == data["last"] - trends.RECENT_YEARS + 1
    board = body["items"]
    for x in board[:5]:
        t = admin_client.get(f"/api/institutions/{x['id']}/trends").json()
        assert [(p["year"], p["avg_score"], p["enough"]) for p in x["trend"]] == [
            (y["year"], y["avg_score"], y["enough"]) for y in t["years"]
        ]
        assert [p["jump"] for p in x["trend"]] == ["avg_score" in y["jumps"] for y in t["years"]]
        assert x["recent_jumps"] == t["recent_jumps"]
    marked = admin_client.get("/api/institutions?jump=true").json()["items"]
    assert {x["id"] for x in marked} == {x["id"] for x in board if x["recent_jumps"]}
    assert data["hand_made"] in {x["id"] for x in marked}
    assert all(y["year"] >= body["recent_from"] for x in marked for y in x["recent_jumps"])
    both = admin_client.get("/api/institutions?jump=true&min_tenders=40").json()["items"]
    assert all(x["tenders"] >= 40 and x["recent_jumps"] for x in both)
    assert data["hand_made"] not in {x["id"] for x in both}  # it has 32 tenders
    order = [x["avg_score"] for x in marked]
    assert order == sorted(order, reverse=True)


def test_trends_only_read(admin_client, data):
    def counts():
        with session_factory()() as db:
            return [
                db.scalar(select(func.count()).select_from(m))
                for m in (RiskScore, RedFlag, NetworkTenderSignal, SubsectorLabel, Tender)
            ]

    before = counts()
    for path in (
        "/api/institutions",
        "/api/institutions?jump=true",
        f"/api/institutions/{data['hand_made']}/trends",
    ):
        assert admin_client.get(path).status_code == 200, path
    assert counts() == before

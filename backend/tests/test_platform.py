"""Platform API: tender search, CSV export, tender detail, company, institutions, dashboard.

Runs the real company graph and the frozen risk model v2 on a small synthetic dataset
(public test seed, never an answer key), then checks the read-only views on top.
"""

import csv
import io
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db import session_factory
from app.explore.levels import level, risk_version
from app.graph.run import run as run_graph
from app.models import (
    Company,
    LabelSource,
    NetworkTenderSignal,
    RedFlag,
    RiskScore,
    SubsectorLabel,
    Tender,
)
from app.risk.run import run as run_risk
from app.risk.v2.config import INDICATORS, RiskConfigV2
from app.routers.explore import _safe
from app.synthetic_load import load

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, for `synthetic`
from synthetic.generate import generate  # noqa: E402

V2 = RiskConfigV2().version


@pytest.fixture(scope="module")
def data():
    dataset, _ = generate("platform-test-public-seed", scale=0.03)  # never the benchmark seed
    with session_factory()() as db:
        load(db, dataset)
        run_graph(db)
        run_risk(db)  # default: the frozen v2
        t = db.scalars(select(Tender).order_by(Tender.id).limit(1)).first()
        rule = db.scalar(select(RiskScore.subsector_code).where(RiskScore.tender_id == t.id))
        other = "laboratori" if rule != "laboratori" else "imazheria"
        db.add(
            SubsectorLabel(
                tender_id=t.id,
                subsector_code=other,
                label_source=LabelSource.model,
                confidence=0.61,
                model_version="clf-test",
            )
        )
        db.commit()
        return {"n": len(dataset["tenders"]), "labelled": t.id}


def _fired(db, code: str) -> set[int]:
    return set(
        db.scalars(
            select(RedFlag.tender_id).where(
                RedFlag.flag_code == code, RedFlag.triggered.is_(True), RedFlag.model_version == V2
            )
        )
    )


def _all(client: TestClient, query: str = "") -> list[dict]:
    out, page = [], 1
    while True:
        r = client.get(f"/api/tenders?page_size=100&page={page}{query}")
        assert r.status_code == 200, r.text
        body = r.json()
        out += body["items"]
        if page >= body["pages"]:
            return out
        page += 1


def test_every_page_needs_login(client, data):
    for path in (
        "/api/tenders",
        "/api/tenders/export.csv",
        f"/api/tenders/{data['labelled']}",
        "/api/companies/1",
        "/api/institutions",
        "/api/institutions/1",
        "/api/stats/dashboard",
        "/api/risk/meta",
    ):
        assert client.get(path).status_code == 401, path


def test_levels_are_bands_of_the_score():
    assert level(None) is None
    assert level(100) == level(90) == "larte"
    assert level(89.99) == level(70) == "mesem"
    assert level(69.99) == level(0) == "ulet"


def test_search_is_sorted_by_v2_score_and_paginated(admin_client, data):
    first = admin_client.get("/api/tenders?page_size=10").json()
    assert first["total"] == data["n"] and first["model_version"] == V2
    assert first["pages"] == -(-data["n"] // 10)
    items = _all(admin_client)
    assert len(items) == data["n"] and len({x["id"] for x in items}) == data["n"]
    scores = [x["score"] for x in items]
    assert scores == sorted(scores, reverse=True)
    assert all(x["level"] == level(x["score"]) for x in items)
    second = admin_client.get("/api/tenders?page_size=10&page=2").json()["items"]
    assert [x["id"] for x in second] == [x["id"] for x in items[10:20]]


def test_flag_filter_keeps_only_tenders_where_every_selected_flag_fired(admin_client, data):
    with session_factory()() as db:
        single, high = _fired(db, "single_bidder"), _fired(db, "high_bid_ratio")
    both = _all(admin_client, "&flag=single_bidder&flag=high_bid_ratio")
    assert {x["id"] for x in both} == single & high
    assert all({"single_bidder", "high_bid_ratio"} <= set(x["flags"]) for x in both)
    one = _all(admin_client, "&flag=single_bidder")
    assert {x["id"] for x in one} == single


def test_other_filters(admin_client, data):
    for x in _all(admin_client, "&level=larte&level=mesem"):
        assert x["score"] >= 70
    for x in _all(admin_client, "&subsector=tjeter"):
        assert x["subsector"]["code"] == "tjeter"
    for x in _all(admin_client, "&value_min=100000&value_max=900000"):
        assert 100_000 <= x["value"] <= 900_000
    dated = _all(admin_client, "&date_from=2018-01-01&date_to=2019-12-31")
    assert dated and all("2018-01-01" <= x["announced_on"] <= "2019-12-31" for x in dated)
    inst = dated[0]["institution"]["id"]
    assert all(x["institution"]["id"] == inst for x in _all(admin_client, f"&institution={inst}"))
    key = dated[0]["key"]
    assert [x["key"] for x in _all(admin_client, f"&q={key.lower()}")] == [key]
    by_date = _all(admin_client, "&sort=date_asc")
    dates = [x["announced_on"] for x in by_date]
    assert dates == sorted(dates)


def test_unknown_codes_are_rejected(admin_client, data):
    for q in ("flag=nope", "level=extreme", "subsector=dentistri", "sort=random"):
        assert admin_client.get(f"/api/tenders?{q}").status_code == 422, q
    assert admin_client.get("/api/institutions?sort=random").status_code == 422


def test_csv_export_has_the_license_notice_and_the_filtered_rows(admin_client, data):
    r = admin_client.get("/api/tenders/export.csv?flag=single_bidder")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    text = r.content.decode("utf-8")
    assert text.startswith("﻿# ")
    notice = [ln for ln in text.splitlines() if ln.lstrip("﻿").startswith("# ")]
    joined = " ".join(notice)
    assert "sintetike" in joined and "CC BY-NC-SA 4.0" in joined
    assert "doi:10.17632/nfhtfwn5nk.2" in joined and "jo provë korrupsioni" in joined
    rows = list(csv.reader(io.StringIO("\n".join(text.splitlines()[len(notice) :]))))
    assert rows[0][0] == "kodi" and "treguesit" in rows[0]
    with session_factory()() as db:
        assert len(rows) - 1 == len(_fired(db, "single_bidder"))
    assert all("single_bidder" in row[-1] for row in rows[1:])


def test_csv_cells_cannot_run_as_formulas():
    assert _safe("=HYPERLINK(1)") == "'=HYPERLINK(1)"
    assert _safe("+1") == "'+1" and _safe("@x") == "'@x"
    assert _safe("Blerje") == "Blerje" and _safe(None) == ""


def test_tender_detail(admin_client, data):
    top = admin_client.get("/api/tenders?page_size=1").json()["items"][0]
    d = admin_client.get(f"/api/tenders/{top['id']}").json()
    assert d["risk"]["score"] == top["score"] and d["risk"]["level"] == top["level"]
    assert d["risk"]["model_version"] == V2 and d["risk"]["reasons"]
    assert [f["code"] for f in d["flags"]] == INDICATORS
    for f in d["flags"]:
        assert (f["evidence"] is not None) == f["triggered"], f
        assert f["weight"] == RiskConfigV2().weights[f["code"]]
    assert {f["code"] for f in d["flags"] if f["triggered"]} == set(top["flags"])
    assert d["network"] is not None and "rotation" in d["network"]
    assert d["subsector"]["rules"]["code"] == top["subsector"]["code"]
    assert d["disclaimer"].endswith("jo provë korrupsioni.")
    assert admin_client.get("/api/tenders/999999").status_code == 404


def test_bid_ratio_is_not_rounded_before_the_page_rounds_it(admin_client, data):
    """0.99746 must reach the page as 0.99746: rounding it to 0.9975 first made the page
    say 99,8% while the high_bid_ratio evidence said 99,7%."""
    with session_factory()() as db:
        rows = db.execute(
            select(Tender.id, Tender.winning_bid, Tender.ceiling_value).where(
                Tender.winning_bid.is_not(None), Tender.ceiling_value > 0
            )
        ).all()
    checked = 0
    for tid, bid, ceiling in rows[:40]:
        got = admin_client.get(f"/api/tenders/{tid}").json()["tender"]["bid_ratio"]
        assert got == pytest.approx(float(bid) / float(ceiling), rel=1e-12)
        checked += 1
    assert checked >= 20


def test_tender_detail_shows_the_classifier_second_opinion(admin_client, data):
    s = admin_client.get(f"/api/tenders/{data['labelled']}").json()["subsector"]
    assert s["classifier"]["confidence"] == 0.61 and s["classifier"]["model_version"] == "clf-test"
    assert s["agree"] is False and s["rules"]["code"] != s["classifier"]["code"]


def test_rotation_and_shared_owner_evidence_names_the_companies(admin_client, data):
    with session_factory()() as db:
        sig = db.scalars(
            select(NetworkTenderSignal).where(NetworkTenderSignal.shared_owner_cobid.is_(True))
        ).first()
        names = dict(db.execute(select(Company.id, Company.name)).all())
    if sig is None:
        pytest.skip("no shared-owner co-bid in this small dataset")
    d = admin_client.get(f"/api/tenders/{sig.tender_id}").json()
    pair = d["network"]["shared_owner"]["pairs"][0]
    assert pair[0]["name"] == names[pair[0]["id"]]
    f = next(x for x in d["flags"] if x["code"] == "shared_owner_cobid")
    assert f["triggered"] and pair[0]["name"] in f["evidence"]
    assert "P-" not in str(d)  # owner codes are never shown


def test_company_profile(admin_client, data):
    top = admin_client.get("/api/tenders?page_size=1").json()["items"][0]
    cid = top["winner"]["id"]
    c = admin_client.get(f"/api/companies/{cid}").json()
    wins = _all(admin_client, f"&company={cid}")
    assert c["stats"]["wins"] == len(wins) == sum(y["tenders"] for y in c["by_year"])
    assert c["risk"]["scored"] == len(wins)
    assert sum(c["risk"]["levels"].values()) == len(wins)
    assert len(c["risk"]["flags"]) == len(INDICATORS)
    assert c["institutions"] and all(i["wins"] >= 1 for i in c["institutions"])
    assert admin_client.get("/api/companies/999999").status_code == 404


def test_institutions_leaderboard_and_detail(admin_client, data):
    board = admin_client.get("/api/institutions").json()["items"]
    avg = [x["avg_score"] for x in board]
    assert avg == sorted(avg, reverse=True)
    assert sum(x["tenders"] for x in board) == data["n"]
    assert all(0 <= x["single_bid_share"] <= 1 for x in board)
    by_hhi = admin_client.get("/api/institutions?sort=hhi&min_tenders=5").json()["items"]
    assert all(x["tenders"] >= 5 for x in by_hhi)
    h = [x["hhi"] for x in by_hhi if x["hhi"] is not None]
    assert h == sorted(h, reverse=True)
    i = admin_client.get(f"/api/institutions/{board[0]['id']}").json()
    assert i["tenders"] == board[0]["tenders"] and i["avg_score"] == board[0]["avg_score"]
    assert sum(y["tenders"] for y in i["by_year"]) == i["tenders"]
    assert i["suppliers"]
    assert admin_client.get("/api/institutions/999999").status_code == 404


def test_dashboard(admin_client, data):
    d = admin_client.get("/api/stats/dashboard").json()
    assert d["scored"] == data["n"] and sum(d["levels"].values()) == data["n"]
    assert sum(y["tenders"] for y in d["by_year"]) == data["n"]
    assert len(d["flags"]) == len(INDICATORS) and 0 < d["with_flag"] <= data["n"]
    assert len(d["top_tenders"]) == 5
    top = [x["score"] for x in d["top_tenders"]]
    assert top == sorted(top, reverse=True)


def test_platform_keeps_reading_v2_after_a_v1_run(data):
    with session_factory()() as db:
        t = db.scalars(select(Tender).limit(1)).first()
        db.add(
            RiskScore(
                tender_id=t.id,
                score=50,
                model_version="risk-1.0-later",
                computed_at=datetime.now(UTC),
            )
        )
        db.flush()
        assert risk_version(db) == V2
        db.rollback()


def test_the_platform_only_reads(admin_client, data):
    def counts():
        with session_factory()() as db:
            return [
                db.scalar(select(func.count()).select_from(m))
                for m in (RiskScore, RedFlag, NetworkTenderSignal, SubsectorLabel)
            ]

    before = counts()
    top = admin_client.get("/api/tenders?page_size=1").json()["items"][0]
    for path in (
        "/api/tenders",
        "/api/tenders/export.csv",
        f"/api/tenders/{top['id']}",
        f"/api/companies/{top['winner']['id']}",
        "/api/institutions",
        f"/api/institutions/{top['institution']['id']}",
        "/api/stats/dashboard",
        "/api/risk/meta",
    ):
        assert admin_client.get(path).status_code == 200, path
    assert counts() == before


def test_v3_becomes_the_app_model_once_stored_and_the_search_can_switch_to_v2(admin_client, data):
    from dataclasses import replace

    from app.explain.facts import gather
    from app.explore.levels import app_model
    from app.risk.v3.config import RiskConfigV3
    from app.whatif.engine import load_base

    # Before a v3 run, the app falls back to v2 everywhere.
    meta = admin_client.get("/api/risk/meta").json()
    assert [m["code"] for m in meta["models"]] == ["v3", "v2"]
    assert meta["default_model"] == "v2" and meta["model_version"] == V2
    assert meta["models"][0]["version"] is None and meta["models"][1]["version"] == V2
    assert admin_client.get("/api/tenders?page_size=1").json()["model_version"] == V2
    assert admin_client.get("/api/tenders?model=v3").json()["total"] == data["n"]

    v3cfg = replace(RiskConfigV3(), iforest_trees=60)
    with session_factory()() as db:
        run_risk(db, v3cfg)
        stored = dict(
            db.execute(
                select(RiskScore.tender_id, RiskScore.score).where(
                    RiskScore.model_version == v3cfg.version
                )
            ).all()
        )
    V3 = v3cfg.version
    assert V3.startswith("risk-3.0-")

    meta = admin_client.get("/api/risk/meta").json()
    assert meta["default_model"] == "v3" and meta["model_version"] == V3
    assert {m["code"]: m["version"] for m in meta["models"]} == {"v2": V2, "v3": V3}

    # The search ranks by v3 by default; v2 is one switch away.
    first = admin_client.get("/api/tenders?page_size=5").json()
    assert first["model"] == "v3" and first["model_version"] == V3
    items = _all(admin_client)
    assert len(items) == data["n"]
    assert [x["score"] for x in items] == sorted(stored.values(), reverse=True)
    assert all(round(stored[x["id"]], 1) == x["score"] for x in items)
    v2 = admin_client.get("/api/tenders?model=v2&page_size=1").json()
    assert v2["model"] == "v2" and v2["model_version"] == V2

    # Every other page reads v3: tender page, "Ma shpjego", profiles, dashboard.
    tid = items[0]["id"]
    detail = admin_client.get(f"/api/tenders/{tid}").json()
    assert detail["model"] == "v3" and detail["risk"]["model_version"] == V3
    assert detail["risk"]["score"] == round(stored[tid], 1)
    assert {f["code"] for f in detail["flags"]} == set(INDICATORS)
    assert all(f["family"] for f in detail["flags"])
    assert detail["network"]["rotation"]["method"] == "graph-1.3"
    with session_factory()() as db:
        assert app_model(db) == "v3"
        assert risk_version(db) == V3 and risk_version(db, "v2") == V2
        assert gather(db, db.get(Tender, tid))["risk"]["model_version"] == V3
        # The what-if page explores v3 by default, and v2 on request.
        assert load_base(db).version == V3 and load_base(db, "v2").version == V2
    assert admin_client.get("/api/stats/dashboard").json()["model_version"] == V3
    company = admin_client.get(f"/api/companies/{items[0]['winner']['id']}").json()
    assert company["model_version"] == V3
    assert company["rotation"] == [] and isinstance(company["rotation_groups"], list)
    inst = admin_client.get(f"/api/institutions/{items[0]['institution']['id']}").json()
    assert inst["model_version"] == V3 and isinstance(inst["rotation_groups"], list)
    assert admin_client.get("/api/institutions").json()["model_version"] == V3
    groups = admin_client.get("/api/network/rotation-groups").json()
    assert groups["model"] == "v3" and groups["method"] == "graph-1.3"

    # Every flagged v3 rotation tender belongs to exactly one listed group.
    with session_factory()() as db:
        fired_rot = set(
            db.scalars(
                select(RedFlag.tender_id).where(
                    RedFlag.flag_code == "bid_rotation",
                    RedFlag.triggered.is_(True),
                    RedFlag.model_version == V3,
                )
            )
        )
    listed = [t["id"] for g in groups["groups"] for t in g["tenders"]]
    assert sorted(listed) == sorted(fired_rot)

    # Filters use the chosen model's indicators; the CSV export follows the switch.
    with session_factory()() as db:
        fired_v3 = set(
            db.scalars(
                select(RedFlag.tender_id).where(
                    RedFlag.flag_code == "single_bidder",
                    RedFlag.triggered.is_(True),
                    RedFlag.model_version == V3,
                )
            )
        )
    got = {x["id"] for x in _all(admin_client, "&flag=single_bidder")}
    assert got == fired_v3
    assert f"# Modeli i rrezikut: {V3}" in admin_client.get("/api/tenders/export.csv").text
    csv_v2 = admin_client.get("/api/tenders/export.csv?model=v2").text
    assert f"# Modeli i rrezikut: {V2}" in csv_v2
    assert admin_client.get("/api/tenders?model=v4").status_code == 422


def test_v3_rotation_evidence_describes_the_group():
    from app.explore.evidence import describe, evidence_company_ids, flag_labels

    ev = {
        "members": [1, 2],
        "partner_ids": [2],
        "turns": [3, 4],
        "changes": 5,
        "p_adjusted": 0.0012,
        "cover_bids": 2,
    }
    text = describe("bid_rotation", 0.0012, 0.01, ev, None, {2: "Beta SHPK"})
    assert "Beta SHPK" in text and "3 + 4" in text and "5 ndërrime" in text
    assert "0,001" in text and "2 oferta mbuluese" in text
    assert evidence_company_ids([RedFlag(flag_code="bid_rotation", evidence=ev)]) == {2}
    assert flag_labels("risk-3.0-x")["bid_rotation"] != flag_labels(V2)["bid_rotation"]

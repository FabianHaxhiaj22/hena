"""Human-in-the-loop feedback: labels, roles, the comparison with the model, Cohen's kappa,
the "Shqyrto më pas" list and the CSV export.

Uses a handful of hand-made tenders with hand-set v2 scores, so every expected number can
be worked out on paper. No answer key is read anywhere.
"""

import csv
import io
import random
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sklearn.metrics import cohen_kappa_score, roc_auc_score
from sqlalchemy import select

from app.db import session_factory
from app.feedback.stats import auc, cohen_kappa, consensus, kappa_words, mean_kappa
from app.main import app
from app.models import NOTE_MAX, Dataset, RiskScore, Role, Tender, TenderLabel, User
from app.security import hash_password
from app.synthetic_load import clear
from tests.conftest import CSRF, login

VERSION = "risk-2.feedback-test"
PASSWORD = "Vleresues-Test-2024!"
# Hand-set scores: 20 tenders, T00 highest. Two sit just around the threshold of 90.
SCORES = [
    100.0, 99.0, 98.0, 97.0, 96.0, 95.0, 94.0, 93.0, 91.0, 90.5,
    89.8, 88.0, 85.0, 80.0, 75.0, 70.0, 60.0, 40.0, 20.0, 5.0,
]  # fmt: skip


@pytest.fixture(scope="module")
def tenders() -> list[int]:
    with session_factory()() as db:
        clear(db)
        ids = []
        for i, s in enumerate(SCORES):
            t = Tender(
                dataset=Dataset.demo,
                source="synthetic",
                source_tender_id=f"SIN-FB-{i:02d}",
                title=f"Blerje testimi {i:02d}",
                announced_on=date(2020, 1, 1 + i),
            )
            db.add(t)
            db.flush()
            db.add(
                RiskScore(tender_id=t.id, score=s, model_version=VERSION, subsector_code="tjeter")
            )
            ids.append(t.id)
        db.commit()
        return ids


def _user(username: str, role: Role, display: str | None = None) -> None:
    with session_factory()() as db:
        db.add(
            User(
                username=username,
                display_name=display,
                role=role,
                password_hash=hash_password(PASSWORD),
                must_change_password=False,
            )
        )
        db.commit()


@pytest.fixture
def as_user():
    """Log in as a fresh user of the given role, each in its own client (own cookie)."""
    clients = []

    def make(username: str, role: Role = Role.analyst, display: str | None = None) -> TestClient:
        _user(username, role, display)
        c = TestClient(app)
        c.__enter__()
        c.headers.update(CSRF)
        assert login(c, username, PASSWORD).status_code == 200
        clients.append(c)
        return c

    yield make
    for c in clients:
        c.__exit__(None, None, None)


def _label(c: TestClient, tid: int, label: str, note: str | None = None):
    return c.post(f"/api/tenders/{tid}/labels", json={"label": label, "note": note})


def _scores() -> list[tuple[int, float, str]]:
    with session_factory()() as db:
        return [
            (r.tender_id, r.score, r.model_version)
            for r in db.scalars(select(RiskScore).order_by(RiskScore.id))
        ]


# ------------------------------------------------------------------ pure statistics


def test_consensus_is_the_strict_majority_else_unclear():
    assert consensus([]) is None
    assert consensus(["confirmed"]) == "confirmed"
    assert consensus(["confirmed", "confirmed", "false_alarm"]) == "confirmed"
    assert consensus(["confirmed", "false_alarm"]) == "unclear"


def test_kappa_by_hand_and_against_scikit_learn():
    # 10 tenders, they agree on 8. Each says "confirmed" 5 times, so chance agreement is
    # 0.5 * 0.5 + 0.5 * 0.5 = 0.5, and kappa = (0.8 - 0.5) / (1 - 0.5) = 0.6.
    c, f = "confirmed", "false_alarm"
    a = [c, c, c, c, c, f, f, f, f, f]
    b = [c, c, c, c, f, c, f, f, f, f]
    assert cohen_kappa(a, b) == pytest.approx(0.6)
    assert cohen_kappa(a, b) == pytest.approx(cohen_kappa_score(a, b))

    rng = random.Random(7)  # noqa: S311 - test data, not security
    cats = ["confirmed", "false_alarm", "unclear"]
    for _ in range(50):
        n = rng.randint(2, 40)
        x = [rng.choice(cats) for _ in range(n)]
        y = [v if rng.random() < 0.6 else rng.choice(cats) for v in x]
        if len(set(x) | set(y)) > 1:
            assert cohen_kappa(x, y) == pytest.approx(cohen_kappa_score(x, y))


def test_kappa_edge_cases():
    assert cohen_kappa([], []) is None
    assert cohen_kappa(["unclear"] * 3, ["unclear"] * 3) is None  # chance explains it all
    assert cohen_kappa(["confirmed", "false_alarm"], ["confirmed", "false_alarm"]) == 1.0
    assert cohen_kappa(["confirmed", "false_alarm"], ["false_alarm", "confirmed"]) == -1.0
    with pytest.raises(ValueError):
        cohen_kappa(["confirmed"], [])
    assert kappa_words(None) is None
    assert kappa_words(-0.1) == "më keq se rastësia"
    assert kappa_words(0.5) == "pajtim mesatar"
    assert kappa_words(0.9) == "pajtim pothuajse i plotë"
    assert mean_kappa([{"kappa": 0.2}, {"kappa": None}, {"kappa": 0.6}]) == pytest.approx(0.4)


def test_auc_against_scikit_learn():
    pos, neg = [99.0, 95.0, 80.0, 80.0], [90.0, 80.0, 40.0]
    expected = roc_auc_score([1] * len(pos) + [0] * len(neg), pos + neg)
    assert auc(pos, neg) == pytest.approx(expected)
    assert auc([], neg) is None


# ------------------------------------------------------------------ roles and privacy


def test_everything_needs_login(client, tenders):
    t = tenders[0]
    for method, path in (
        ("get", f"/api/tenders/{t}/labels"),
        ("post", f"/api/tenders/{t}/labels"),
        ("delete", f"/api/tenders/{t}/labels"),
        ("get", "/api/feedback/summary"),
        ("get", "/api/feedback/next"),
        ("get", "/api/feedback/export.csv"),
    ):
        kw = {"json": {"label": "confirmed"}} if method == "post" else {}
        assert getattr(client, method)(path, **kw).status_code == 401, path


def test_viewers_can_neither_label_nor_see_labels_or_notes(as_user, tenders):
    analyst = as_user("analiste1")
    assert _label(analyst, tenders[0], "confirmed", "Sekret i analistit").status_code == 200
    viewer = as_user("lexues1", Role.viewer)
    t = tenders[0]
    assert _label(viewer, t, "false_alarm").status_code == 403
    for path in (
        f"/api/tenders/{t}/labels",
        "/api/feedback/summary",
        "/api/feedback/next",
        "/api/feedback/export.csv",
    ):
        r = viewer.get(path)
        assert r.status_code == 403, path
        assert "Sekret" not in r.text
    # The tender page a viewer does see carries no label and no note.
    page = viewer.get(f"/api/tenders/{t}")
    assert page.status_code == 200
    assert "Sekret" not in page.text and "label" not in page.json()


def test_admins_can_label(as_user, tenders):
    admin = as_user("shefi1", Role.admin)
    assert _label(admin, tenders[1], "unclear").status_code == 200


# ------------------------------------------------------------------ labelling


def test_label_records_who_when_and_the_score_seen(as_user, tenders):
    c = as_user("analiste1", display="Ana Analiste")
    r = _label(c, tenders[2], "confirmed", "  Oferta e vetme, afat 2 ditë.  ")
    assert r.status_code == 200, r.text
    mine = r.json()["mine"]
    assert mine["label"] == "confirmed"
    assert mine["note"] == "Oferta e vetme, afat 2 ditë."  # trimmed
    assert mine["user"]["name"] == "Ana Analiste"
    assert mine["score_at_label"] == SCORES[2] and mine["model_version"] == VERSION
    assert mine["created_at"] and mine["updated_at"]
    assert r.json()["others"] == [] and r.json()["note_max"] == NOTE_MAX
    with session_factory()() as db:
        lab = db.scalar(select(TenderLabel).where(TenderLabel.tender_id == tenders[2]))
        assert lab.user_id == db.scalar(select(User.id).where(User.username == "analiste1"))


def test_users_change_only_their_own_label(as_user, tenders):
    a, b = as_user("analiste1"), as_user("analiste2")
    t = tenders[3]
    first = _label(a, t, "confirmed", "e para").json()["mine"]
    assert _label(b, t, "false_alarm", "jo").status_code == 200
    changed = _label(a, t, "unclear", None).json()
    assert changed["mine"]["label"] == "unclear" and changed["mine"]["note"] is None
    assert changed["mine"]["created_at"] == first["created_at"]
    assert changed["mine"]["updated_at"] >= first["updated_at"]
    # B's label is untouched, and shows up for A as someone else's.
    assert [o["label"] for o in changed["others"]] == ["false_alarm"]
    assert b.get(f"/api/tenders/{t}/labels").json()["mine"]["label"] == "false_alarm"
    with session_factory()() as db:
        assert len(db.scalars(select(TenderLabel).where(TenderLabel.tender_id == t)).all()) == 2
    # Withdrawing removes only A's label.
    assert a.delete(f"/api/tenders/{t}/labels").json()["mine"] is None
    assert a.delete(f"/api/tenders/{t}/labels").status_code == 404
    assert b.get(f"/api/tenders/{t}/labels").json()["mine"]["label"] == "false_alarm"


def test_notes_are_short_and_labels_are_known(as_user, tenders):
    c = as_user("analiste1")
    t = tenders[4]
    assert _label(c, t, "confirmed", "x" * NOTE_MAX).status_code == 200
    assert _label(c, t, "confirmed", "x" * (NOTE_MAX + 1)).status_code == 422
    assert _label(c, t, "confirmed", "   ").json()["mine"]["note"] is None
    assert _label(c, t, "fraud").status_code == 422
    assert _label(c, 999_999, "confirmed").status_code == 404


def test_labels_never_change_the_frozen_scores(as_user, tenders):
    before = _scores()
    a, b = as_user("analiste1"), as_user("analiste2")
    for t in tenders[:10]:
        _label(a, t, "false_alarm", "alarm i rremë")
        _label(b, t, "confirmed")
    a.delete(f"/api/tenders/{tenders[0]}/labels")
    a.get("/api/feedback/summary")
    a.get("/api/feedback/next")
    assert _scores() == before
    assert a.get(f"/api/tenders/{tenders[0]}").json()["risk"]["score"] == SCORES[0]


# ------------------------------------------------------------------ summary


def test_summary_counts_compares_with_the_model_and_measures_agreement(as_user, tenders):
    a = as_user("analiste1", display="Ana")
    b = as_user("analiste2", display="Beni")
    c = as_user("analiste3", display="Cela")
    # A and B both label the top 12 tenders; they disagree on two.
    a_labels = ["confirmed"] * 6 + ["false_alarm"] * 4 + ["unclear"] * 2
    b_labels = list(a_labels)
    b_labels[5], b_labels[6] = "false_alarm", "confirmed"
    for t, x, y in zip(tenders[:12], a_labels, b_labels, strict=True):
        assert _label(a, t, x).status_code == 200
        assert _label(b, t, y).status_code == 200
    # C labels one low-scored tender alone.
    _label(c, tenders[18], "false_alarm")

    s = a.get("/api/feedback/summary").json()
    assert s["model_version"] == VERSION and "nuk e ndryshojnë" in s["notice"]
    tot = s["totals"]
    assert (tot["labels"], tot["tenders"], tot["labelers"]) == (25, 13, 3)
    assert tot["by_label"] == {"confirmed": 12, "false_alarm": 9, "unclear": 4}
    # Per tender: 5 agreed confirmed, 3 agreed false alarm, tenders 5 and 6 tied, 2 unclear,
    # plus C's false alarm.
    assert tot["by_consensus"] == {"confirmed": 5, "false_alarm": 4, "unclear": 4}
    assert [x["name"] for x in s["labelers"]] == ["Ana", "Beni", "Cela"]

    lvl = {x["code"]: x for x in s["by_level"]}
    # Scores >= 90: tenders 0-9. 0-4 confirmed, 5-6 tied, 7-9 false alarms.
    assert lvl["larte"] == {
        "code": "larte",
        "label": "i lartë",
        "labelled": 10,
        "confirmed": 5,
        "false_alarm": 3,
        "unclear": 2,
    }
    assert lvl["mesem"]["labelled"] == 2 and lvl["mesem"]["unclear"] == 2
    assert lvl["ulet"]["labelled"] == 1 and lvl["ulet"]["false_alarm"] == 1
    assert s["top"] == []  # only 20 tenders: a top 50 would be everything

    sep = s["separation"]
    pos, neg = SCORES[:5], [SCORES[i] for i in (7, 8, 9, 18)]
    assert (sep["n_confirmed"], sep["n_false_alarm"]) == (5, 4)
    assert sep["auc"] == pytest.approx(roc_auc_score([1] * 5 + [0] * 4, pos + neg), abs=1e-3)

    ag = s["agreement"]
    assert ag["tenders_multi"] == 12 and ag["method"] == "cohen"
    assert ag["kappa"] == pytest.approx(cohen_kappa_score(a_labels, b_labels), abs=1e-3)
    (pair,) = ag["pairs"]
    assert {pair["a"]["name"], pair["b"]["name"]} == {"Ana", "Beni"}
    assert pair["n"] == 12 and pair["observed"] == pytest.approx(10 / 12, abs=1e-3)
    assert pair["few"] is False and ag["words"]


def test_summary_top_k_uses_the_list_order(as_user, tenders, monkeypatch):
    from app.feedback import service

    monkeypatch.setattr(service, "TOP_K", (3, 10))
    c = as_user("analiste1")
    _label(c, tenders[0], "confirmed")
    _label(c, tenders[2], "false_alarm")
    _label(c, tenders[5], "confirmed")
    _label(c, tenders[15], "confirmed")
    top = {x["k"]: x for x in c.get("/api/feedback/summary").json()["top"]}
    assert top[3] == {"k": 3, "labelled": 2, "confirmed": 1, "false_alarm": 1, "unclear": 0}
    assert top[10]["labelled"] == 3 and top[10]["confirmed"] == 2


def test_empty_summary(as_user, tenders):
    s = as_user("analiste1").get("/api/feedback/summary").json()
    assert s["totals"]["labels"] == 0
    assert s["agreement"]["kappa"] is None and s["agreement"]["method"] is None
    assert s["separation"]["auc"] is None


# ------------------------------------------------------------------ active learning


def test_next_to_review_starts_at_the_threshold(as_user, tenders):
    a = as_user("analiste1")
    items = a.get("/api/feedback/next?limit=5").json()["items"]
    # Distances to 90: 90.5 -> 0.5, 89.8 -> 0.2, 91 -> 1, 88 -> 2, 93 -> 3.
    assert [x["score"] for x in items] == [89.8, 90.5, 91.0, 88.0, 93.0]
    assert [x["side"] for x in items] == ["nen", "mbi", "mbi", "nen", "mbi"]
    assert items[0]["distance"] == 0.2 and items[0]["n_labels"] == 0
    assert items[0]["key"] == "SIN-FB-10" and items[0]["title"]

    # What I labelled leaves my list; a tender with one label from someone else stays.
    _label(a, tenders[10], "unclear")
    b = as_user("analiste2")
    assert [x["score"] for x in a.get("/api/feedback/next?limit=2").json()["items"]] == [90.5, 91.0]
    first_b = b.get("/api/feedback/next?limit=1").json()["items"][0]
    assert first_b["score"] == 89.8 and first_b["n_labels"] == 1
    # Once two analysts labelled it, it has its agreement data and leaves every list.
    _label(b, tenders[10], "confirmed")
    c = as_user("analiste3")
    assert c.get("/api/feedback/next?limit=1").json()["items"][0]["score"] == 90.5
    assert a.get("/api/feedback/next?limit=51").status_code == 422


# ------------------------------------------------------------------ export


def test_csv_export_has_every_label_and_is_formula_safe(as_user, tenders):
    a = as_user("analiste1")
    b = as_user("analiste2")
    _label(a, tenders[0], "confirmed", "=HYPERLINK(1)")
    _label(b, tenders[0], "false_alarm")
    _label(a, tenders[19], "unclear", "Shënim me ë dhe ç")
    r = a.get("/api/feedback/export.csv")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert "hena-vleresimet.csv" in r.headers["content-disposition"]
    text = r.content.decode("utf-8-sig")
    lines = text.splitlines()
    assert any("nuk e ndryshojnë rezultatin" in x for x in lines if x.startswith("#"))
    rows = list(csv.DictReader(io.StringIO("\n".join(x for x in lines if not x.startswith("#")))))
    assert len(rows) == 3
    by = {(x["kodi_tenderit"], x["perdoruesi"]): x for x in rows}
    first = by[("SIN-FB-00", "analiste1")]
    assert first["vleresimi"] == "confirmed"
    assert first["vleresimi_tekst"] == "E konfirmuar si e dyshimtë"
    assert first["shenimi"] == "'=HYPERLINK(1)"
    assert first["rezultati_kur_u_vleresua"] == "100.0" and first["niveli_sot"] == "i lartë"
    assert first["modeli_kur_u_vleresua"] == VERSION and first["vleresuar_me"]
    assert by[("SIN-FB-19", "analiste1")]["shenimi"] == "Shënim me ë dhe ç"
    assert by[("SIN-FB-00", "analiste2")]["vleresimi_tekst"] == "Alarm i rremë"

"""Tender dossier (PDF): who may download it, what it contains and in which order, the
footer and page numbers on every page, embedded fonts, the "Ma shpjego" source, and that
it reads only the model outputs (never analyst labels, users or audit events).

Runs the real company graph and the frozen risk model v2 on a small synthetic dataset
(public test seed). The document generator's answer key is never bound or read.
"""

import io
import re
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader
from reportlab.pdfbase import pdfmetrics
from sqlalchemy import delete, event, func, select

from app import models
from app.db import get_engine, session_factory
from app.documents.run import analyze
from app.documents.run import load as load_documents
from app.dossier import content as dossier_content
from app.dossier import pdf as dossier_pdf
from app.explain import facts as facts_mod
from app.explain import template
from app.graph.run import run as run_graph
from app.llm import client as llm_client
from app.llm.client import LLMError
from app.models import (
    NetworkTenderSignal,
    RedFlag,
    RiskScore,
    Tender,
    TenderDocument,
    TenderExplanation,
)
from app.risk.run import run as run_risk
from app.synthetic_load import load
from tests.conftest import CSRF, login

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, for `synthetic`
from synthetic import documents as D  # noqa: E402
from synthetic.generate import generate  # noqa: E402

FOOTER = "Të dhëna sintetike · Rezultati tregon sinjale rreziku, jo provë korrupsioni."
SECTIONS = [
    "Verdikti",
    "Pse?",
    "Provat",
    "Sinjalet e rrjetit",
    "Dokumenti",
    "Ma shpjego",
    "Faktet",
    "Metodologjia",
]


class ExplodingLLM:
    """Fails the test if anything asks the LLM: the dossier must never call it."""

    provider, model = "fake", "fake-1"
    calls = 0

    def complete_json(self, *a, **k):
        ExplodingLLM.calls += 1
        raise LLMError("the dossier must not call the LLM")


@pytest.fixture(autouse=True)
def _no_llm_calls():
    llm_client.clear_override()
    llm_client.set_client_for_tests(ExplodingLLM())
    yield
    assert ExplodingLLM.calls == 0
    llm_client.clear_override()


@pytest.fixture(scope="module")
def data():
    dataset, _ = generate("dossier-test-public-seed", scale=0.03)  # never the benchmark seed
    docs, _ = D.generate_documents(dataset, "dossier-test-public-seed", n=20, groups=("dev",))
    with session_factory()() as db:
        load(db, dataset)
        run_graph(db)
        run_risk(db)  # default: the frozen v2
        load_documents(db, docs)
        analyze(db, "rules", workers=2)
        db.execute(delete(TenderExplanation))
        db.commit()
        with_doc = db.scalar(select(TenderDocument.tender_id).order_by(TenderDocument.id))
        top = db.scalar(select(RiskScore.tender_id).order_by(RiskScore.score.desc()).limit(1))
        docs_ids = set(db.scalars(select(TenderDocument.tender_id)))
        no_doc = next(
            t for t in db.scalars(select(Tender.id).order_by(Tender.id)) if t not in docs_ids
        )
        shared = db.scalar(
            select(NetworkTenderSignal.tender_id)
            .where(NetworkTenderSignal.shared_owner_cobid.is_(True))
            .limit(1)
        )
    return {"doc": with_doc, "top": top, "no_doc": no_doc, "shared": shared}


def _text(pdf: bytes) -> list[str]:
    return [p.extract_text() or "" for p in PdfReader(io.BytesIO(pdf)).pages]


def _render(tender_id: int) -> tuple[dict, bytes]:
    with session_factory()() as db:
        c = dossier_content.build(db, tender_id)
    return c, dossier_pdf.render(c)


def _strings(x) -> list[str]:
    if isinstance(x, str):
        return [x]
    if isinstance(x, dict):
        return [s for v in x.values() for s in _strings(v)]
    if isinstance(x, list | tuple):
        return [s for v in x for s in _strings(v)]
    return []


# ------------------------------------------------------------------ access


def test_needs_login(client: TestClient, data):
    r = client.get(f"/api/tenders/{data['doc']}/dossier.pdf")
    assert r.status_code == 401
    assert r.headers["content-type"].startswith("application/json")


def test_every_logged_in_role_can_download(admin_client: TestClient, data):
    from app.main import app

    r = admin_client.get(f"/api/tenders/{data['doc']}/dossier.pdf")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["cache-control"] == "no-store"
    assert re.fullmatch(
        r'attachment; filename="hena-dosja-SIN-T-\d+\.pdf"', r.headers["content-disposition"]
    )
    assert r.content.startswith(b"%PDF-")
    for role in ("analyst", "viewer"):
        made = admin_client.post(
            "/api/users", json={"username": f"dosja-{role}", "display_name": role, "role": role}
        )
        assert made.status_code == 201, made.text
        with TestClient(app) as other:
            other.headers.update(CSRF)
            assert login(other, f"dosja-{role}", made.json()["password"]).status_code == 200
            # Logged in, but the one-time password is not replaced yet: not allowed.
            assert other.get(f"/api/tenders/{data['doc']}/dossier.pdf").status_code == 403
            changed = other.post(
                "/api/auth/change-password",
                json={
                    "current_password": made.json()["password"],
                    "new_password": "Dosja-E-Re-2026!",
                },
            )
            assert changed.status_code == 200, changed.text
            got = other.get(f"/api/tenders/{data['doc']}/dossier.pdf")
            assert got.status_code == 200 and got.content.startswith(b"%PDF-"), role


def test_unknown_tender_is_404(admin_client: TestClient):
    assert admin_client.get("/api/tenders/99999999/dossier.pdf").status_code == 404


# ------------------------------------------------------------------ contents


def test_sections_in_order_with_footer_and_page_numbers_on_every_page(data):
    c, pdf = _render(data["doc"])
    pages = _text(pdf)
    n = len(pages)
    assert n >= 3
    for i, page in enumerate(pages, start=1):
        flat = " ".join(page.split())
        assert FOOTER in flat, f"page {i} has no footer"
        assert f"Faqja {i} nga {n}" in flat, f"page {i} has no page number"
    cover = " ".join(pages[0].split())
    t = c["tender"]
    for s in (t["key"], "Hëna", "DOSJA E TENDERIT", "Gjeneruar më", c["versions"]["risk"]):
        assert s in cover, s
    assert " ".join(t["title"].split()[:2]) in cover
    body = " ".join(" ".join(pages[1:]).split())
    at = [body.find(f"{k} {title}") for k, title in enumerate(SECTIONS, start=1)]
    assert all(x >= 0 for x in at), dict(zip(SECTIONS, at, strict=True))
    assert at == sorted(at)
    # the table of contents on the cover lists the same sections
    for k, title in enumerate(SECTIONS, start=1):
        assert f"{k}. {title}" in cover


def test_verdict_reasons_and_evidence_match_the_tender_page(admin_client: TestClient, data):
    page = admin_client.get(f"/api/tenders/{data['top']}").json()
    c, pdf = _render(data["top"])
    text = " ".join(" ".join(_text(pdf)).split())
    v = c["verdict"]
    assert v["level"] == page["risk"]["level"] and v["score"] == page["risk"]["score"]
    assert v["label"] in text and v["score_text"] in text
    assert v["label"] == "Rrezik i lartë"  # the top-scored tender
    shown = [r for r in page["risk"]["reasons"] if r["kind"] != "none"]
    assert [r["label"] for r in c["reasons"]] == [r["label"] for r in shown]
    shares = [r["share"] for r in c["reasons"]]
    assert abs(sum(shares) - 1) < 1e-9
    fired = [f for f in page["flags"] if f["triggered"]]
    assert [f["evidence"] for f in c["evidence"]["fired"]] == [f["evidence"] for f in fired]
    for f in fired:
        assert " ".join(f["label"].split()) in text
    assert f"{len(fired)} nga {len(page['flags'])} treguesit u ndezën" in text


def test_facts_network_and_document_sections(admin_client: TestClient, data):
    page = admin_client.get(f"/api/tenders/{data['doc']}").json()
    c, pdf = _render(data["doc"])
    text = " ".join(" ".join(_text(pdf)).split())
    facts = dict(c["facts"])
    assert facts["Kodi"] == page["tender"]["key"]
    assert facts["Blerësi"] == page["tender"]["institution"]["name"]
    assert facts["Fituesi"] == page["tender"]["winner"]["name"]
    for k in ("Blerësi", "Fituesi", "Oferta fituese", "Fondi limit", "Procedura", "Shpallur"):
        assert k in text
    assert c["documents"]["available"] and c["documents"]["rules"] is not None
    assert "Rregullat" in text and "Çmimi për njësi" in text and "Burimi i sasisë" in text
    assert c["network"] is not None and "HHI i blerësit" in text
    assert "BLERËSI" in text and "KOMPANITË" in text  # the diagram's labels
    _, other = _render(data["no_doc"])
    assert "Ky tender nuk ka dokument kriteresh" in " ".join(" ".join(_text(other)).split())


def test_shared_owners_appear_in_text_and_diagram(data):
    if data["shared"] is None:
        pytest.skip("no shared-owner tender in this small dataset")
    c, pdf = _render(data["shared"])
    assert c["network"]["shared_owner"] and c["diagram"]["shared_owner"]
    text = " ".join(" ".join(_text(pdf)).split())
    assert "kanë një pronar të përbashkët" in text and "pronar i përbashkët" in text


def test_diagram_caps_the_rows_and_marks_rotation():
    dossier_pdf.register_fonts()
    companies = [
        {"id": i, "name": f"Kompania {i} sh.p.k.", "winner": i == 3, "bid": True}
        for i in range(1, 21)
    ]
    companies.append({"id": 99, "name": "Partneri", "winner": False, "bid": False})
    d = dossier_pdf.diagram(
        {
            "institution": "Spitali Rajonal i Testinës me një emër shumë të gjatë",
            "companies": companies,
            "rotation": (3, 99),
            "shared_owner": [(1, 2)],
        }
    )
    texts = [x.text for x in d.getContents() if hasattr(x, "text")]
    labels = [
        x.text
        for g in d.getContents()
        if hasattr(g, "contents")
        for x in g.contents
        if hasattr(x, "text")
    ]
    assert "rotacion" in labels and "pronar i përbashkët" in labels
    assert "nuk ofertoi këtu" in texts and "fitues" in texts
    # every label stays inside the drawing (and so inside the page margins)
    for x in [*d.getContents(), *(y for g in d.getContents() for y in getattr(g, "contents", []))]:
        if hasattr(x, "text") and x.textAnchor == "start":
            assert x.x + pdfmetrics.stringWidth(x.text, x.fontName, x.fontSize) <= d.width, x.text
    assert any(t.startswith("+ ") and "kompani të tjera" in t for t in texts)
    assert sum(1 for t in texts if t.startswith("Kompania")) < 20


# ------------------------------------------------------------------ fonts and characters


def test_fonts_are_embedded_and_cover_every_character(data):
    c, pdf = _render(data["doc"])
    reader = PdfReader(io.BytesIO(pdf))
    seen = set()
    for page in reader.pages:
        fonts = page["/Resources"]["/Font"]
        for ref in fonts.values():
            f = ref.get_object()
            if f.get("/Subtype") == "/Type0":
                f = f["/DescendantFonts"][0].get_object()
            seen.add(str(f["/BaseFont"]))
            desc = f["/FontDescriptor"].get_object()
            assert "/FontFile2" in desc, f"{f['/BaseFont']} is not embedded"
    assert any("Schibsted" in s or "Sans" in s for s in seen)
    assert any("Serif" in s for s in seen)
    # every character the dossier prints exists in the embedded fonts (no empty boxes)
    dossier_pdf.register_fonts()
    chars = set("".join(_strings(c))) | set("ëçËÇ«»≤≥·–—…")
    for name in ("Sans", "Serif"):
        face = pdfmetrics.getFont(name).face
        missing = {ch for ch in chars if ch.isprintable() and ord(ch) not in face.charToGlyph}
        assert not missing, (name, missing)
    text = "".join(_text(pdf))
    for ch in "ëçËÇ":
        assert ch in text  # extracted back as the same characters, not boxes or ?


# ------------------------------------------------------------------ "Ma shpjego"


def _cache(tender_id: int, paragraphs: list[str]) -> None:
    with session_factory()() as db:
        t = db.get(Tender, tender_id)
        digest = facts_mod.digest(facts_mod.gather(db, t))
        db.execute(delete(TenderExplanation).where(TenderExplanation.tender_id == tender_id))
        db.add(
            TenderExplanation(
                tender_id=tender_id,
                facts_sha256=digest,
                mode="llm",
                provider="fake",
                llm_model="fake-1",
                text="\n\n".join([*paragraphs, template.DISCLAIMER]),
            )
        )
        db.commit()


def test_explanation_uses_the_guarded_llm_text_else_the_template(data):
    tid = data["top"]
    with session_factory()() as db:
        db.execute(delete(TenderExplanation))
        db.commit()
        base = template.paragraphs(facts_mod.gather(db, db.get(Tender, tid)))
    c, pdf = _render(tid)
    assert c["explanation"]["mode"] == "template" and c["explanation"]["paragraphs"] == base
    assert "Shpjegim me shabllon" in " ".join(" ".join(_text(pdf)).split())

    score = c["verdict"]["score"]
    grounded = f"Ky tender mori {round(score)} pikë nga 100, sepse ka disa sinjale rreziku."
    _cache(tid, [grounded])
    c, pdf = _render(tid)
    assert c["explanation"]["mode"] == "llm"
    assert c["explanation"]["paragraphs"] == [grounded]
    text = " ".join(" ".join(_text(pdf)).split())
    assert grounded in text and "fake-1" in text
    assert text.count(template.DISCLAIMER) >= 2  # added by the code, not left to the model

    # A cached text the guard rejects today (an invented name) is not printed.
    _cache(tid, ["Kompania fitoi sepse e njihte drejtorin Zogaj nga Tirana."])
    c, _ = _render(tid)
    assert c["explanation"]["mode"] == "template"
    assert "Zogaj" not in " ".join(c["explanation"]["paragraphs"])
    with session_factory()() as db:
        db.execute(delete(TenderExplanation))
        db.commit()


# ------------------------------------------------------------------ internal data


def test_reads_only_the_listed_tables_and_writes_nothing(data):
    statements: list[str] = []

    def record(conn, cursor, statement, *args):
        statements.append(statement.lower())

    engine = get_engine()
    tables = ("risk_scores", "red_flags", "network_tender_signals", "tender_explanations")
    with session_factory()() as db:
        before = {
            t: db.scalar(select(func.count()).select_from(models.Base.metadata.tables[t]))
            for t in tables
        }
    event.listen(engine, "before_cursor_execute", record)
    try:
        for tid in (data["doc"], data["top"], data["no_doc"]):
            _render(tid)
    finally:
        event.remove(engine, "before_cursor_execute", record)
    assert statements
    assert not any(s.lstrip().startswith(("insert", "update", "delete")) for s in statements)
    used = {
        m
        for s in statements
        for m in re.findall(r"\b(?:from|join)\s+\"?([a-z_]+)\"?", s)
        if m in models.Base.metadata.tables
    }
    assert used <= dossier_content.TABLES, used - dossier_content.TABLES
    for internal in ("users", "audit_events", "tender_labels"):
        assert internal not in dossier_content.TABLES
        assert not any(re.search(rf"\b{internal}\b", s) for s in statements), internal
    with session_factory()() as db:
        after = {
            t: db.scalar(select(func.count()).select_from(models.Base.metadata.tables[t]))
            for t in tables
        }
    assert before == after


def test_analyst_labels_and_notes_never_appear(admin_client: TestClient, data):
    """Analyst labels (PR #12) are internal. Where the table exists, a label with a note is
    stored and must not reach the dossier; the table check above covers every query."""
    label_model = getattr(models, "TenderLabel", None)
    if label_model is None:
        pytest.skip("analyst labels are not part of this branch yet")
    note = "SHËNIM I BRENDSHËM: mos e publiko"
    with session_factory()() as db:
        user = db.scalars(select(models.User).limit(1)).first()
        db.add(
            label_model(
                tender_id=data["top"],
                user_id=user.id,
                label=next(iter(models.FeedbackLabel)),
                note=note,
            )
        )
        db.commit()
    r = admin_client.get(f"/api/tenders/{data['top']}/dossier.pdf")
    text = " ".join(" ".join(_text(r.content)).split())
    assert note not in text and "BRENDSHËM" not in text
    assert "Vlerësimi i analistit" not in text


def test_fired_flags_in_the_pdf_are_the_stored_ones(data):
    c, _ = _render(data["top"])
    with session_factory()() as db:
        version = c["verdict"]["model_version"]
        n = db.scalar(
            select(func.count())
            .select_from(RedFlag)
            .where(
                RedFlag.tender_id == data["top"],
                RedFlag.model_version == version,
                RedFlag.triggered.is_(True),
            )
        )
    assert len(c["evidence"]["fired"]) == n


def test_many_different_tenders_lay_out(data):
    """Every tender with a document, the ones with the most bidders and the highest and
    lowest scores: each renders, with the footer on every page."""
    with session_factory()() as db:
        ids = set(db.scalars(select(TenderDocument.tender_id)))
        ids |= set(db.scalars(select(Tender.id).order_by(Tender.num_bidders.desc()).limit(5)))
        ids |= set(db.scalars(select(RiskScore.tender_id).order_by(RiskScore.score).limit(3)))
        ids |= set(
            db.scalars(select(RiskScore.tender_id).order_by(RiskScore.score.desc()).limit(3))
        )
    assert len(ids) >= 20
    for tid in sorted(ids):
        _, pdf = _render(tid)
        pages = _text(pdf)
        assert all(FOOTER in " ".join(p.split()) for p in pages), tid

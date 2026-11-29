"""Document analysis: rule extractor, LLM path with grounding, fallback, storage, API."""

import json
import sys
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db import session_factory
from app.documents import rules
from app.documents.analyze import analyze_text, unit_price
from app.documents.llm import SCHEMA, ground
from app.documents.run import analyze, export, load
from app.llm import client as llm_client
from app.llm.client import LLMError, llm_status
from app.models import AiRun, DocumentAnalysis, TenderDocument
from app.synthetic_load import load as load_dataset

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, for `synthetic`
from synthetic import documents as D  # noqa: E402
from synthetic.generate import generate  # noqa: E402

DOC = """Spitali Rajonal Testina
DOKUMENTET E TENDERIT – KRITERET E VEÇANTA DHE SPECIFIKIMET TEKNIKE

Objekti i prokurimit: Blerje fijesh kirurgjikale
Fondi limit: 1.250.000 lekë pa TVSH.

1. Përshkrimi i mallit
Artikulli: Fije kirurgjikale e resorbueshme 2-0.
Sasia e kërkuar: 1 200 kuti.

2. Specifikimet teknike
- 36 copë në kuti.
- Malli duhet të jetë i markës Zorvex, modeli ZO-420.
- Referencë orientuese: Kalimed KA-100 ose ekuivalent.
- Ofertuesi duhet të paraqesë autorizim nga prodhuesi ose nga distributori i tij.

3. Kushtet e dorëzimit
- Afati i dorëzimit: 30 ditë nga nënshkrimi i kontratës.
- Garancia: 12 muaj.
"""


class FakeLLM:
    provider, model = "fake", "fake-1"

    def __init__(self, answer=None, error=None):
        self.answer, self.error, self.calls = answer, error, 0

    def complete_json(self, system, user, schema, max_tokens=4096):
        self.calls += 1
        assert schema is SCHEMA and "Dokumenti" in user
        if self.error:
            raise LLMError(self.error)
        return self.answer


GOOD = {
    "item": "Fije kirurgjikale e resorbueshme 2-0",
    "quantity": 1200,
    "unit": "kuti",
    "quantity_evidence": "Sasia e kërkuar: 1 200 kuti.",
    "tailored_requirements": [
        {
            "text": "Malli duhet të jetë i markës Zorvex, modeli ZO-420.",
            "brand": "Zorvex",
            "reason": "markë e caktuar",
        }
    ],
}


@pytest.fixture(autouse=True)
def _no_real_llm():
    llm_client.clear_override()
    yield
    llm_client.clear_override()


# ---------------------------------------------------------------- rules


def test_rules_find_quantity_among_distractors():
    ex = rules.extract(DOC)
    assert (ex.quantity, ex.unit) == (1200, "kuti")
    assert "Sasia" in ex.quantity_evidence
    assert ex.item == "Fije kirurgjikale e resorbueshme 2-0"


@pytest.mark.parametrize(
    "line,q,unit",
    [
        ("Sasia e kërkuar: 1.200 copë.", 1200, "copë"),
        ("Sasia e kërkuar: 15 000 cope.", 15000, "copë"),
        ("Do të furnizohen gjithsej 250 flakone solucion fiziologjik 0,9%, 500 ml.", 250, "flakon"),
        ("Numri i njësive: 3400 (litra).", 3400, "litër"),
        ("| 1 | Garza sterile 10 × 10 cm | pako | 800 |", 800, "pako"),
    ],
)
def test_rules_quantity_formats(line, q, unit):
    text = "1. Përshkrimi\n| Nr. | Artikulli | Njësia | Sasia |\n" + line + "\n- Garancia: 12 muaj."
    ex = rules.extract(text)
    assert (ex.quantity, ex.unit) == (q, unit)


def test_rules_no_quantity():
    assert rules.extract("Garancia: 12 muaj. Afati: 30 ditë.").quantity is None


@pytest.mark.parametrize(
    "line,flagged,brand",
    [
        ("Malli duhet të jetë i markës Zorvex, modeli ZO-420.", True, "Zorvex"),
        (
            "Artikulli duhet të jetë kompatibël vetëm me pajisjen Belonix BE-210 që disponon "
            "institucioni.",
            True,
            "Belonix",
        ),
        ("Dimensionet duhet të jenë saktësisht 235 × 132 × 131 mm, pa tolerancë.", True, None),
        ("Ofertuesi duhet të jetë distributor i autorizuar i prodhuesit Kalavia.", True, "Kalavia"),
        ("Referencë orientuese: Zorvex ZO-420 ose ekuivalent.", False, None),
        ("Malli duhet të ketë markim CE dhe certifikatë ISO 13485.", False, None),
        ("Ofertuesi paraqet autorizim nga prodhuesi ose nga distributori i tij.", False, None),
    ],
)  # fmt: skip
def test_rules_tailored(line, flagged, brand):
    found = rules.find_tailored(f"2. Specifikimet\n- {line}\n")
    assert bool(found) is flagged
    if flagged:
        assert found[0].brand == brand and found[0].reason


def test_unit_price():
    assert unit_price(Decimal("1200000"), 1200) == Decimal("1000.00")
    assert unit_price(Decimal("100"), 3) == Decimal("33.33")
    assert unit_price(None, 5) is None and unit_price(Decimal("5"), None) is None
    assert unit_price(Decimal("5"), 0) is None


# ------------------------------------------------------------------ LLM


def test_grounding_keeps_supported_values():
    ex, notes = ground(GOOD, DOC)
    assert (ex.quantity, ex.unit, ex.tailored) == (1200, "kuti", True)
    assert ex.tailored_requirements[0].brand == "Zorvex" and notes == []


def test_grounding_drops_invented_values():
    invented = {
        **GOOD,
        "quantity": 5000,  # not in the evidence
        "tailored_requirements": [
            {"text": "Malli duhet të jetë i markës Fiktiva.", "brand": "Fiktiva", "reason": "x"},
            {
                "text": "Malli duhet të jetë i markës Zorvex, modeli ZO-420.",
                "brand": "Brand-i-shpikur",
                "reason": "x",
            },
        ],
    }
    ex, notes = ground(invented, DOC)
    assert ex.quantity is None and ex.unit is None
    assert len(ex.tailored_requirements) == 1 and ex.tailored_requirements[0].brand is None
    assert len(notes) == 2
    ex, notes = ground({**GOOD, "quantity_evidence": "Sasia: 1200 kuti (shpikur)"}, DOC)
    assert ex.quantity is None


def test_llm_mode_uses_client_and_falls_back_on_error():
    a = analyze_text(DOC, "auto", FakeLLM(GOOD))
    assert a.mode == "llm" and a.provider == "fake" and a.extraction.quantity == 1200
    b = analyze_text(DOC, "auto", FakeLLM(error="provider error 503"))
    assert b.mode == "rules" and "503" in b.fallback_reason and b.extraction.quantity == 1200
    c = analyze_text(DOC, "llm", FakeLLM(error="provider error 503"))
    assert c.mode == "none" and c.extraction.quantity is None
    d = analyze_text(DOC, "auto", None)
    assert d.mode == "rules" and d.fallback_reason
    assert analyze_text(DOC, "rules", FakeLLM(GOOD)).mode == "rules"


def test_llm_status_without_key(monkeypatch):
    from app.config import get_settings

    for k in ("HENA_LLM_API_KEY", "GEMINI_API_KEY", "HENA_LLM_PROVIDER", "HENA_LLM_MODEL"):
        monkeypatch.delenv(k, raising=False)
    get_settings.cache_clear()
    try:
        assert llm_status().mode == "rules"
        monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
        get_settings.cache_clear()
        s = llm_status()
        assert (s.mode, s.provider, s.model) == ("llm", "gemini", "gemini-3.1-flash-lite")
        assert "test-key" not in json.dumps(s.as_dict())
        monkeypatch.setenv("HENA_LLM_PROVIDER", "none")
        get_settings.cache_clear()
        assert llm_status().mode == "rules"
    finally:
        get_settings.cache_clear()


# ------------------------------------------------------------- storage


@pytest.fixture(scope="module")
def loaded():
    dataset, _ = generate("documents-backend-public-seed", scale=0.03)
    # dev phrasings only: these tests check storage, where the rules are exact; accuracy on
    # held-out phrasings is measured by benchmark/evaluate_documents.py, not asserted here.
    docs, truth = D.generate_documents(
        dataset, "documents-backend-public-seed", n=25, groups=("dev",)
    )
    with session_factory()() as db:
        load_dataset(db, dataset)
        load(db, docs)
    return dataset, docs, truth


def test_load_refuses_truth_and_replaces(loaded):
    _, docs, truth = loaded
    with session_factory()() as db:
        with pytest.raises(ValueError, match="truth"):
            load(db, truth)
        assert load(db, docs) == 25
        assert db.scalar(select(func.count()).select_from(TenderDocument)) == 25


def test_analyze_rules_and_llm_side_by_side(loaded, tmp_path):
    _, docs, truth = loaded
    with session_factory()() as db:
        r = analyze(db, "rules", workers=2)
        assert r["summary"]["modes"] == {"rules": 25}
        llm_client.set_client_for_tests(FakeLLM(error="provider error 503"))
        r2 = analyze(db, "llm", workers=2)
        assert r2["summary"]["modes"] == {"none": 25}
        rows = db.scalars(select(DocumentAnalysis)).all()
        assert sorted({x.mode for x in rows}) == ["llm", "rules"] and len(rows) == 50
        rules_rows = [x for x in rows if x.mode == "rules"]
        by_key = {d.doc_key: d for d in db.scalars(select(TenderDocument))}
        for x in rules_rows:
            key = next(k for k, d in by_key.items() if d.id == x.document_id)
            assert float(x.quantity) == truth["documents"][key]["quantity"]
            assert x.unit_price is not None and x.unit_price > 0
        assert (
            db.scalar(
                select(func.count()).select_from(AiRun).where(AiRun.kind == "document_analysis")
            )
            >= 2
        )
    digest = export(r, tmp_path / "x.json")
    body = json.loads((tmp_path / "x.json").read_text(encoding="utf-8"))
    assert len(digest) == 64 and len(body["analyses"]) == 25
    assert "tailored_lines" not in json.dumps(body)  # values only, no truth


def test_document_api(loaded, admin_client: TestClient):
    with session_factory()() as db:
        analyze(db, "rules")
        doc = db.scalars(select(TenderDocument).limit(1)).first()
    r = admin_client.get(f"/api/tenders/{doc.tender_id}/document")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["document"]["text"] == doc.text
    assert "rules" in {a["mode"] for a in body["analyses"]}
    assert admin_client.get("/api/documents").json()["computed"] is True
    s = admin_client.get("/api/llm/status").json()
    assert set(s) == {"mode", "provider", "model", "reason"}  # never the key itself


def test_retry_repeats_only_failed_llm_calls(loaded):
    from app.documents.run import retry_failed

    with session_factory()() as db:
        llm_client.set_client_for_tests(FakeLLM(error="rate limited by the provider"))
        first = analyze(db, "llm", workers=2)
        assert first["summary"]["modes"] == {"none": 25}
        previous = {
            "model_versions": first["versions"],
            "summary": first["summary"],
            "analyses": first["analyses"],
        }
        previous["analyses"][0] = {**previous["analyses"][0], "mode": "llm", "fallback": None}
        llm_client.clear_override()
        good = FakeLLM({**GOOD, "quantity": None, "quantity_evidence": None})
        llm_client.set_client_for_tests(good)
        merged = retry_failed(db, previous, workers=2)
        assert good.calls == 24  # the one that had succeeded is not repeated
        assert merged["summary"]["modes"] == {"llm": 25}
        assert merged["summary"]["attempts"] == 2 and merged["summary"]["retried"] == 24
        n_llm = db.scalar(
            select(func.count()).select_from(DocumentAnalysis).where(DocumentAnalysis.mode == "llm")
        )
        assert n_llm == 25

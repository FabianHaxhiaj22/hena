""" "Ma shpjego": built only from facts; LLM answers that add anything are rejected."""

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from app.db import session_factory
from app.explain import facts as facts_mod
from app.explain import llm as explain_llm
from app.explain import template
from app.llm import client as llm_client
from app.llm.client import LLMError
from app.models import RiskScore, Tender, TenderExplanation
from app.synthetic_load import load

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, for `synthetic`
from synthetic.generate import generate  # noqa: E402

REASONS = [
    {
        "kind": "flag",
        "code": "single_bidder",
        "label": "Vetëm një ofertues",
        "display": None,
        "contribution": 0.3,
    },
    {
        "kind": "flag",
        "code": "repeat_winner",
        "label": "I njëjti fitues te i njëjti institucion",
        "display": "6 nga 8 tenderë (75%)",
        "contribution": 0.2,
    },
]


class FakeLLM:
    provider, model = "fake", "fake-1"

    def __init__(self, paragraphs=None, error=None, code="provider_error"):
        self.paragraphs, self.error, self.code, self.calls = paragraphs, error, code, 0

    def complete_json(self, system, user, schema, max_tokens=4096):
        self.calls += 1
        if self.error:
            raise LLMError(self.error, self.code)
        return {"paragraphs": self.paragraphs}


@pytest.fixture(autouse=True)
def _reset_llm():
    llm_client.clear_override()
    yield
    llm_client.clear_override()


@pytest.fixture(scope="module")
def tender_id():
    dataset, _ = generate("explain-test-public-seed", scale=0.02)
    with session_factory()() as db:
        load(db, dataset)
        t = db.scalars(select(Tender).where(Tender.num_bidders == 1).limit(1)).first()
        db.add(
            RiskScore(
                tender_id=t.id,
                subsector_code="laboratori",
                score=93.4,
                rule_component=0.4,
                anomaly_component=0.2,
                reasons=REASONS,
                model_version="risk-2.0-test",
            )
        )
        db.commit()
        return t.id


def _facts(tid):
    with session_factory()() as db:
        return facts_mod.gather(db, db.get(Tender, tid))


def test_template_uses_only_facts(tender_id):
    f = _facts(tender_id)
    paras = template.render(f)
    text = " ".join(paras)
    assert f["tender"]["title"] in text and f["tender"]["institution"] in text
    assert "93 pikë nga 100" in text and "6 nga 8 tenderë (75%)" in text
    assert (
        template.pct(0.9975) == "99,8%"
        and template.pct(0.5) == "50%"
        and template.pct(1.0) == "100%"
    )
    assert "Ofertoi vetëm një kompani." in text
    assert paras[-1] == template.DISCLAIMER
    # The template's own numbers pass the grounding check.
    assert explain_llm.check(paras[:-1], f, "\n".join(paras[:-1])) is None


def test_facts_digest_changes_with_facts(tender_id):
    f = _facts(tender_id)
    assert facts_mod.digest(f) == facts_mod.digest(_facts(tender_id))
    assert facts_mod.digest({**f, "appeals_upheld": 9}) != facts_mod.digest(f)


def test_check_rejects_invented_numbers_and_names(tender_id):
    f = _facts(tender_id)
    base = "\n".join(template.paragraphs(f))
    ok = [f"Tenderi «{f['tender']['title']}» mori 93 pikë nga 100."]
    assert explain_llm.check(ok, f, base) is None
    assert "numër" in explain_llm.check(["Ky tender kushtoi 777.777 lekë."], f, base)
    assert "emër" in explain_llm.check(["Kontrata shkoi te Zorbaxia Farma."], f, base)


FACTS = {
    "tender": {
        "title": "Blerje karburanti",
        "institution": "Spitali Rajonal Dolingora",
        "winner": "Ulmaloneta Trade SHA",
        "winning_bid": 1688000.0,
        "year": 2014,
    }
}


@pytest.mark.parametrize(
    "sentence",
    [
        # The 4a browser check: Gemini wrote "Spitalin", the facts say "Spitali".
        "Kontrata u nënshkrua nga Spitalin Rajonal Dolingora.",
        "Këtë herë fitoi Ulmalonetës Trade, e vetmja ofertuese.",
        # Ordinary nouns the model capitalised are not names.
        "Për Spitalet publike kjo nuk është e zakonshme.",
        "Ankesa shkoi te Komisioni i Prokurimit Publik.",
        "Sipas të dhënave: Institucioni bleu me afat të shkurtër.",
        "Kështu, Fituesi mori kontratën – Oferta ishte afër fondit.",
        "Tenderi «Blerje karburanti» u shpall në 2014.",
    ],
)
def test_check_accepts_case_forms_and_ordinary_words(sentence):
    assert explain_llm.check([sentence], FACTS, "") is None


@pytest.mark.parametrize(
    ("sentence", "word"),
    [
        ("Kontrata shkoi te Zorbaxia Farma.", "Zorbaxia"),
        ("Kjo ndodhi në Tiranë.", "Tiranë"),
        # A made-up company that merely starts like an ordinary noun is still a name.
        ("Fitoi edhe Tenderiana SHPK.", "Tenderiana"),
        ("Fitoi edhe Ulmalonia Trade.", "Ulmalonia"),
        ("Vendimin e mori te Ministria.", "Ministria"),
    ],
)
def test_check_still_rejects_invented_names(sentence, word):
    assert explain_llm.check([sentence], FACTS, "") == f"emër që nuk është në të dhëna: {word}"


def test_check_still_rejects_invented_numbers():
    assert "777" in explain_llm.check(["Vlera ishte 777 lekë."], FACTS, "")
    assert "2019" in explain_llm.check(["Ndodhi në 2019."], FACTS, "")
    assert explain_llm.check(["Oferta ishte 1 688 000 lekë."], FACTS, "") is None


def test_llm_answer_is_used_only_when_grounded(tender_id):
    f = _facts(tender_id)
    base = template.paragraphs(f)
    good = FakeLLM([f"Ky tender mori 93 pikë nga 100 te {f['risk']['subsector']}."])
    paras, problem = explain_llm.write(good, f, base)
    assert problem is None and paras[-1] == template.DISCLAIMER and "93 pikë" in paras[0]
    bad = FakeLLM(["Kompania fitoi 12 tenderë të tjerë në 2019."])
    paras, problem = explain_llm.write(bad, f, base)
    assert problem == "guard_rejected" and paras == [*base, template.DISCLAIMER]
    paras, problem = explain_llm.write(FakeLLM(error="provider error 503"), f, base)
    assert problem == "provider_error" and paras == [*base, template.DISCLAIMER]
    paras, problem = explain_llm.write(FakeLLM([]), f, base)
    assert problem == "empty_answer" and paras == [*base, template.DISCLAIMER]


@pytest.mark.parametrize("code", llm_client.REASONS)
def test_reason_codes_pass_through_only_from_the_allowlist(code):
    assert llm_client.reason_code(code) == code


@pytest.mark.parametrize(
    "code", [None, "", "provider error 503", "Traceback (most recent call last)"]
)
def test_unknown_reason_codes_become_provider_error(code):
    assert llm_client.reason_code(code) == "provider_error"


def test_explanation_api_sends_codes_never_error_text(tender_id, admin_client: TestClient):
    """The detail (status code, what the guard caught) stays in the server log."""
    with session_factory()() as db:
        db.execute(delete(TenderExplanation))
        db.commit()
    detail = "provider error 503 at /internal/path"
    llm_client.set_client_for_tests(FakeLLM(error=detail, code="rate_limited"))
    r = admin_client.get(f"/api/tenders/{tender_id}/explanation")
    assert r.status_code == 200 and r.json()["fallback_reason"] == "rate_limited"
    assert "503" not in r.text and "/internal/path" not in r.text

    llm_client.clear_override()
    invented = "Kompania Zzyzx fitoi 12 tenderë të tjerë."
    llm_client.set_client_for_tests(FakeLLM([invented]))
    r = admin_client.get(f"/api/tenders/{tender_id}/explanation")
    assert r.json()["fallback_reason"] == "guard_rejected" and "Zzyzx" not in r.text

    llm_client.clear_override()
    llm_client.set_client_for_tests(None)
    r = admin_client.get(f"/api/tenders/{tender_id}/explanation")
    assert r.json()["fallback_reason"] in llm_client.REASONS


def test_explanation_api_template_and_llm_cache(tender_id, admin_client: TestClient):
    llm_client.set_client_for_tests(None)
    r = admin_client.get(f"/api/tenders/{tender_id}/explanation")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["mode"] == "template" and body["paragraphs"][-1] == template.DISCLAIMER

    fake = FakeLLM(["Ky tender mori 93 pikë nga 100, sepse ofertoi vetëm një kompani."])
    llm_client.clear_override()
    llm_client.set_client_for_tests(fake)
    with session_factory()() as db:
        db.execute(delete(TenderExplanation))
        db.commit()
    first = admin_client.get(f"/api/tenders/{tender_id}/explanation").json()
    second = admin_client.get(f"/api/tenders/{tender_id}/explanation").json()
    assert first["mode"] == "llm" and first["cached"] is False
    assert second["cached"] is True and second["paragraphs"] == first["paragraphs"]
    assert fake.calls == 1
    forced = admin_client.get(f"/api/tenders/{tender_id}/explanation?mode=template").json()
    assert forced["mode"] == "template" and fake.calls == 1
    with session_factory()() as db:
        assert db.scalar(select(func.count()).select_from(TenderExplanation)) == 1


def test_lookup_and_not_found(tender_id, admin_client: TestClient):
    with session_factory()() as db:
        key = db.get(Tender, tender_id).source_tender_id
    r = admin_client.get("/api/tenders/lookup", params={"key": key.lower()})
    assert r.status_code == 200 and r.json()["id"] == tender_id
    assert (
        admin_client.get("/api/tenders/lookup", params={"key": "SIN-T-999999"}).status_code == 404
    )
    assert admin_client.get("/api/tenders/99999999/explanation").status_code == 404


def test_endpoints_need_login(client: TestClient, tender_id):
    for path in (
        f"/api/tenders/{tender_id}/explanation",
        f"/api/tenders/{tender_id}/document",
        "/api/documents",
        "/api/llm/status",
    ):
        assert client.get(path).status_code == 401, path

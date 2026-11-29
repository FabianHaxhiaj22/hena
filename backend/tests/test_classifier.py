"""Subsector classifier: training on train templates only, evaluation, storage, API."""

import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.classifier import service
from app.classifier.evaluate import CODES, evaluate, keyword_predict, metrics, render_markdown
from app.classifier.model import ClassifierConfig, normalize_title, train
from app.classifier.run import run as run_classifier
from app.db import session_factory
from app.models import AiRun, LabelSource, SubsectorLabel, Tender
from app.synthetic_load import load

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, for `synthetic`
from synthetic.generate import generate  # noqa: E402
from synthetic.titles import build_corpus  # noqa: E402

FAST = ClassifierConfig(c_grid=(2.0,), cv_folds=3)


@pytest.fixture(scope="module")
def corpus():
    return build_corpus(per_template=6, per_template_seen=2)


@pytest.fixture(scope="module")
def evaluated(corpus):
    return evaluate(corpus, FAST)


def test_normalize_title_matches_keyword_rules():
    assert normalize_title("Blerje REAGENTËSH, p/ lab.") == "blerje reagentesh p lab"
    assert normalize_title(None) == ""


def test_training_never_sees_held_out_templates(corpus):
    model = train(corpus["records"], FAST)
    assert model.n_train == sum(r["split"] == "train" for r in corpus["records"])
    # Relabelling every test record must not change the model at all.
    poisoned = [
        {**r, "subsector": "tjeter"} if r["split"] != "train" else r for r in corpus["records"]
    ]
    other = train(poisoned, FAST)
    titles = [r["title"] for r in corpus["records"][:50]]
    assert model.predict(titles) == other.predict(titles)


def test_version_depends_on_config():
    assert ClassifierConfig().version == ClassifierConfig().version
    assert ClassifierConfig().version != FAST.version
    assert ClassifierConfig().version.startswith("clf-")


def test_predictions_are_probabilities(corpus):
    model = train(corpus["records"], FAST)
    p = model.predict(["Blerje reagentësh për laboratorin biokimik"])[0]
    assert p["subsector"] in CODES and 0 < p["confidence"] <= 1
    assert [t["probability"] for t in p["top"]] == sorted(
        (t["probability"] for t in p["top"]), reverse=True
    )
    assert model.predict([]) == []


def test_metrics_and_confusion():
    m = metrics(["laboratori", "laboratori", "tjeter"], ["laboratori", "tjeter", "tjeter"])
    assert m["accuracy"] == pytest.approx(2 / 3, abs=1e-4)
    assert sum(map(sum, m["confusion"])) == 3
    assert m["per_class"]["laboratori"]["recall"] == 0.5
    assert m["per_class"]["tjeter"]["precision"] == 0.5


def test_keyword_baseline_is_the_risk_models_rules():
    assert keyword_predict(["Blerje stentesh koronare", "Diçka pa fjalë kyçe"]) == [
        "kardiologjia",
        "tjeter",
    ]


def test_report_is_on_held_out_templates(evaluated, corpus):
    _, rep = evaluated
    n_test = sum(r["split"] == "test" for r in corpus["records"])
    assert rep["n_test"] == n_test
    for method in ("keyword", "classifier"):
        assert rep[method]["all"]["n"] == n_test
        assert sum(map(sum, rep[method]["all"]["confusion"])) == n_test
        assert rep[method]["non_generic"]["n"] + rep[method]["generic"]["n"] == n_test
    held = {t for ts in corpus["meta"]["held_out_templates"].values() for t in ts}
    assert {t["template"] for t in rep["templates"]} == held
    assert "seen_templates" in rep
    lo, hi = rep["comparison_non_generic"]["ci95"]
    assert lo <= rep["comparison_non_generic"]["difference"] <= hi
    md = render_markdown(rep, "Test")
    assert "## Confusion matrix: classifier" in md and "held-out" in md


def test_run_labels_tenders_without_touching_rule_labels(corpus):
    dataset, _ = generate("classifier-test-public-seed", scale=0.02)
    with session_factory()() as db:
        load(db, dataset)
        tid = db.scalar(select(Tender.id).limit(1))
        db.add(
            SubsectorLabel(tender_id=tid, subsector_code="tjeter", label_source=LabelSource.rule)
        )
        db.commit()
        obj = run_classifier(db, corpus, FAST)
        n_tenders = db.scalar(select(func.count()).select_from(Tender))
        n_model = db.scalar(
            select(func.count())
            .select_from(SubsectorLabel)
            .where(SubsectorLabel.label_source == LabelSource.model)
        )
        n_rule = db.scalar(
            select(func.count())
            .select_from(SubsectorLabel)
            .where(SubsectorLabel.label_source == LabelSource.rule)
        )
        assert n_model == n_tenders and n_rule == 1
        assert obj.kind == "subsector_classifier"
        app = obj.report["app_tenders"]
        assert app["tenders"] == n_tenders and 0 <= app["agreement_with_rules"] <= 1
        # Running again replaces the model labels instead of duplicating them.
        run_classifier(db, corpus, FAST)
        assert (
            db.scalar(
                select(func.count())
                .select_from(SubsectorLabel)
                .where(SubsectorLabel.label_source == LabelSource.model)
            )
            == n_tenders
        )
        assert db.scalar(select(func.count()).select_from(AiRun)) >= 2


def test_classifier_api(admin_client: TestClient, corpus, tmp_path, monkeypatch):
    from app.config import get_settings

    r = admin_client.get("/api/classifier")
    assert r.status_code == 200
    path = tmp_path / "corpus.json"
    path.write_text(json.dumps(corpus, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("HENA_TITLE_CORPUS", str(path))
    get_settings.cache_clear()
    service.reset()
    try:
        r = admin_client.post("/api/classifier/predict", json={"title": "Blerje antibiotikësh"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["classifier"]["subsector"] in CODES
        assert body["keyword"]["subsector"] == "ilacet_pergjithshme"
        assert admin_client.post("/api/classifier/predict", json={"title": ""}).status_code == 422
    finally:
        get_settings.cache_clear()
        service.reset()


def test_classifier_api_needs_login(client: TestClient):
    assert client.get("/api/classifier").status_code == 401
    assert client.post("/api/classifier/predict", json={"title": "x"}).status_code == 401

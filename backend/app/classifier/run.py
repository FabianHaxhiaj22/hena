"""Train the classifier, evaluate it on held-out templates, and label the app's tenders.

    python -m app.classifier.run [--corpus /data/synthetic/title_corpus.json]

Writes, for every synthetic tender, one subsector_labels row with label_source="model"
(subsector, probability, model version), and one ai_runs row (kind
"subsector_classifier") with the held-out evaluation and how often the classifier agrees
with the keyword rules on the app's tenders. Agreement is not accuracy: the app's true
subsectors are never read. The risk model keeps using the keyword rules; its own
subsector_labels rows (label_source="rule") are not touched.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.classifier.evaluate import evaluate
from app.classifier.model import ClassifierConfig, TrainedClassifier
from app.db import session_factory
from app.models import AiRun, Dataset, LabelSource, SubsectorLabel, Tender
from app.risk.subsector import classify as keyword_classify

DATASET = Dataset.demo
KIND = "subsector_classifier"
DEFAULT_CORPUS = Path("/data/synthetic/title_corpus.json")
SUMMARY_KEYS = ("all", "non_generic", "original_templates", "new_templates", "generic")


def summarize(report: dict) -> dict:
    """The parts of the evaluation the API shows (the full report is in the Markdown file)."""

    def short(m: dict) -> dict:
        return {k: m[k] for k in ("n", "accuracy", "macro_f1")}

    out = {
        "model_version": report["model_version"],
        "chosen_c": report["chosen_c"],
        "n_train": report["n_train"],
        "n_test": report["n_test"],
        "held_out_templates": report["corpus"]["held_out_templates"],
        "keyword": {k: short(report["keyword"][k]) for k in SUMMARY_KEYS},
        "classifier": {k: short(report["classifier"][k]) for k in SUMMARY_KEYS},
        "confusion": {
            "labels": [c for c in report["keyword"]["all"]["per_class"]],
            "keyword": report["keyword"]["all"]["confusion"],
            "classifier": report["classifier"]["all"]["confusion"],
        },
        "comparison_non_generic": report["comparison_non_generic"],
    }
    if "seen_templates" in report:
        out["seen_templates"] = {
            k: short(report["seen_templates"][k]) for k in ("keyword", "classifier")
        }
    return out


def label_tenders(db: Session, model: TrainedClassifier) -> dict:
    rows = db.execute(
        select(Tender.id, Tender.title, Tender.cpv_code).where(Tender.dataset == DATASET)
    ).all()
    ids = select(Tender.id).where(Tender.dataset == DATASET)
    db.execute(
        delete(SubsectorLabel).where(
            SubsectorLabel.tender_id.in_(ids), SubsectorLabel.label_source == LabelSource.model
        )
    )
    preds = model.predict([r.title or "" for r in rows])
    agree = Counter()
    for r, p in zip(rows, preds, strict=True):
        db.add(
            SubsectorLabel(
                tender_id=r.id,
                subsector_code=p["subsector"],
                label_source=LabelSource.model,
                confidence=p["confidence"],
                model_version=model.version,
            )
        )
        rule, how = keyword_classify(r.title, r.cpv_code)
        agree["same" if rule == p["subsector"] else "different"] += 1
        agree[f"rule_by_{how}"] += 1
    n = len(rows)
    return {
        "tenders": n,
        "agreement_with_rules": round(agree["same"] / n, 4) if n else None,
        "rules_decided_by": {
            k.removeprefix("rule_by_"): v for k, v in agree.items() if k.startswith("rule_by_")
        },
        "predicted": dict(Counter(p["subsector"] for p in preds)),
    }


def run(db: Session, corpus: dict, cfg: ClassifierConfig | None = None) -> AiRun:
    cfg = cfg or ClassifierConfig()
    model, report = evaluate(corpus, cfg)
    app_data = label_tenders(db, model)
    obj = AiRun(
        dataset=DATASET,
        kind=KIND,
        model_version=model.version,
        config={**cfg.as_dict(), "corpus_seed": corpus["meta"]["seed"]},
        report={**summarize(report), "app_tenders": app_data},
    )
    db.add(obj)
    db.commit()
    return obj


def main() -> None:
    ap = argparse.ArgumentParser(description="Train, evaluate and apply the subsector classifier.")
    ap.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    args = ap.parse_args()
    corpus = json.loads(args.corpus.read_text(encoding="utf-8"))
    with session_factory()() as db:
        obj = run(db, corpus)
    r = obj.report
    print(
        f"{obj.model_version}: held-out accuracy (non-generic) keyword "
        f"{r['keyword']['non_generic']['accuracy']:.3f}, classifier "
        f"{r['classifier']['non_generic']['accuracy']:.3f}; labelled "
        f"{r['app_tenders']['tenders']} tenders, agreement with rules "
        f"{r['app_tenders']['agreement_with_rules']}"
    )


if __name__ == "__main__":
    main()

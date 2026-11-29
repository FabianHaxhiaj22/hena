"""Evaluate the classifier against the keyword rules on held-out title templates.

    python -m app.classifier.evaluate --corpus <title_corpus.json> --report <report.md>
                                      [--json <report.json>]

Both methods see only the title (no CPV code). The keyword baseline is the risk model's
own rule set (app/risk/subsector.classify), unchanged. The classifier is trained on the
corpus's "train" templates only; every number below is on the held-out "test" templates,
which neither method was built or tuned on. (The keyword rules were written for the
original generator templates, some of which are among the held-out ones: the
"original vs new templates" breakdown shows how much that helps them.)

The corpus is generated with a public seed by synthetic/titles.py. No answer key of any
dataset is read.
"""

import argparse
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from app.classifier.model import ClassifierConfig, TrainedClassifier, train
from app.models import SUBSECTORS
from app.risk.subsector import classify as keyword_classify

CODES = [code for code, _ in SUBSECTORS]
NAMES = dict(SUBSECTORS)
SHORT = {
    "imazheria": "Imaz",
    "laboratori": "Lab",
    "pediatria": "Ped",
    "onkologjia": "Onko",
    "kardiologjia": "Kard",
    "anestezi_reanimacion": "Anest",
    "kirurgjia_sallat": "Kirur",
    "ilacet_pergjithshme": "Ilaç",
    "tjeter": "Tjet",
}


def keyword_predict(titles: list[str]) -> list[str]:
    return [keyword_classify(t, None)[0] for t in titles]


def metrics(y_true: list[str], y_pred: list[str]) -> dict:
    n = len(y_true)
    correct = sum(a == b for a, b in zip(y_true, y_pred, strict=True))
    per_class = {}
    f1s = []
    for c in CODES:
        tp = sum(a == c and b == c for a, b in zip(y_true, y_pred, strict=True))
        fp = sum(a != c and b == c for a, b in zip(y_true, y_pred, strict=True))
        fn = sum(a == c and b != c for a, b in zip(y_true, y_pred, strict=True))
        p = tp / (tp + fp) if tp + fp else 0.0
        r = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * p * r / (p + r) if p + r else 0.0
        support = tp + fn
        per_class[c] = {
            "precision": round(p, 4),
            "recall": round(r, 4),
            "f1": round(f1, 4),
            "support": support,
        }
        if support:
            f1s.append(f1)
    matrix = [[0] * len(CODES) for _ in CODES]
    for a, b in zip(y_true, y_pred, strict=True):
        matrix[CODES.index(a)][CODES.index(b)] += 1
    return {
        "n": n,
        "accuracy": round(correct / n, 4) if n else None,
        "macro_f1": round(sum(f1s) / len(f1s), 4) if f1s else None,
        "per_class": per_class,
        "confusion": matrix,
    }


def paired_comparison(y: list[str], a: list[str], b: list[str], seed: int = 0) -> dict:
    """Disagreement counts (McNemar) and a bootstrap 95% interval for acc(b) − acc(a)."""
    only_a = sum(pa == t and pb != t for t, pa, pb in zip(y, a, b, strict=True))
    only_b = sum(pb == t and pa != t for t, pa, pb in zip(y, a, b, strict=True))
    diffs = [(pb == t) - (pa == t) for t, pa, pb in zip(y, a, b, strict=True)]
    rng = random.Random(seed)  # noqa: S311 - bootstrap resampling, not security
    n = len(diffs)
    boots = sorted(sum(diffs[rng.randrange(n)] for _ in range(n)) / n for _ in range(1000))
    return {
        "only_baseline_correct": only_a,
        "only_classifier_correct": only_b,
        "difference": round(sum(diffs) / n, 4),
        "ci95": [round(boots[25], 4), round(boots[974], 4)],
    }


def evaluate(corpus: dict, cfg: ClassifierConfig | None = None) -> tuple[TrainedClassifier, dict]:
    records = corpus["records"]
    model = train(records, cfg)
    test = [r for r in records if r["split"] == "test"]
    titles = [r["title"] for r in test]
    y = [r["subsector"] for r in test]
    kw = keyword_predict(titles)
    clf = [p["subsector"] for p in model.predict(titles)]

    def subset(pred: list[str], keep) -> dict:
        idx = [i for i, r in enumerate(test) if keep(r)]
        return metrics([y[i] for i in idx], [pred[i] for i in idx])

    subsets = {
        "all": lambda r: True,
        "non_generic": lambda r: not r["generic"],
        "original_templates": lambda r: r["original"] and not r["generic"],
        "new_templates": lambda r: not r["original"] and not r["generic"],
        "generic": lambda r: r["generic"],
    }
    result = {
        "keyword": {k: subset(kw, f) for k, f in subsets.items()},
        "classifier": {k: subset(clf, f) for k, f in subsets.items()},
    }
    # Clean ablation: each held-out template once, without the variation step.
    clean = sorted({(r["clean"], r["subsector"]) for r in test if not r["generic"]})
    ct, cy = [c for c, _ in clean], [s for _, s in clean]
    result["clean_templates"] = {
        "keyword": metrics(cy, keyword_predict(ct)),
        "classifier": metrics(cy, [p["subsector"] for p in model.predict(ct)]),
    }
    # The circular test, for contrast: training templates in new random surface forms.
    seen = [r for r in records if r["split"] == "seen"]
    if seen:
        st, sy = [r["title"] for r in seen], [r["subsector"] for r in seen]
        result["seen_templates"] = {
            "keyword": metrics(sy, keyword_predict(st)),
            "classifier": metrics(sy, [p["subsector"] for p in model.predict(st)]),
        }
    # Per held-out template: accuracy of both, to show where each one fails.
    per_t: dict[str, list] = defaultdict(lambda: [0, 0, 0, "", ""])
    for r, k, c in zip(test, kw, clf, strict=True):
        if r["generic"]:
            continue
        row = per_t[r["template"]]
        row[0] += 1
        row[1] += k == r["subsector"]
        row[2] += c == r["subsector"]
        row[3], row[4] = r["clean"], r["subsector"]
    result["templates"] = [
        {
            "template": t,
            "text": v[3],
            "subsector": v[4],
            "n": v[0],
            "keyword_accuracy": round(v[1] / v[0], 4),
            "classifier_accuracy": round(v[2] / v[0], 4),
        }
        for t, v in sorted(per_t.items())
    ]
    ng = [i for i, r in enumerate(test) if not r["generic"]]
    result["comparison_non_generic"] = paired_comparison(
        [y[i] for i in ng], [kw[i] for i in ng], [clf[i] for i in ng]
    )
    result["comparison_all"] = paired_comparison(y, kw, clf)
    keyword_rule = Counter(keyword_classify(t, None)[1] for t in titles)
    report = {
        "model_version": model.version,
        "config": (cfg or ClassifierConfig()).as_dict(),
        "chosen_c": model.c,
        "cv_accuracy_by_c": model.cv_accuracy,
        "corpus": corpus["meta"],
        "n_train": model.n_train,
        "n_test": len(test),
        "keyword_fell_back_to_default": round(keyword_rule.get("default", 0) / len(test), 4),
        **result,
    }
    return model, report


# ------------------------------------------------------------------------ report


def _pct(v: float | None) -> str:
    return "–" if v is None else f"{v * 100:.1f}%"


def _matrix_md(m: list[list[int]]) -> str:
    head = "| true \\ predicted | " + " | ".join(SHORT[c] for c in CODES) + " |"
    sep = "|---|" + "---:|" * len(CODES)
    rows = [
        f"| {NAMES[c]} | "
        + " | ".join(f"**{v}**" if i == j else str(v) for j, v in enumerate(r))
        + " |"
        for i, (c, r) in enumerate(zip(CODES, m, strict=True))
    ]
    return "\n".join([head, sep, *rows])


def render_markdown(rep: dict, title: str) -> str:
    kw, cl = rep["keyword"], rep["classifier"]
    cmp_ng, cmp_all = rep["comparison_non_generic"], rep["comparison_all"]
    lines = [
        f"# {title}",
        "",
        "*Generated by `python -m app.classifier.evaluate`. Every number is on **held-out title "
        "templates**: phrasings that neither the keyword rules nor the classifier was built or "
        "tuned on. The corpus is synthetic (public seed); no answer key was read.*",
        "",
        f"- Classifier: `{rep['model_version']}`, TF-IDF (word 1–2-grams + character 2–5-grams) "
        f"+ logistic regression, C = {rep['chosen_c']} (chosen by template-grouped "
        f"cross-validation on the training templates: {rep['cv_accuracy_by_c']})",
        "- Baseline: the risk model's keyword rules (`app/risk/subsector.py`), title only "
        "(no CPV code), unchanged",
        f"- Corpus: `{rep['corpus']['seed']}`, {rep['n_train']} training titles, "
        f"{rep['n_test']} test titles; held-out templates per subsector: "
        + ", ".join(f"{s} {len(t)}" for s, t in rep["corpus"]["held_out_templates"].items()),
        "",
        "## Headline (held-out templates)",
        "",
        "| Test titles | n | Keyword rules | Classifier |",
        "|---|---:|---:|---:|",
    ]
    labels = {
        "all": "All (incl. generic titles)",
        "non_generic": "Non-generic",
        "original_templates": "… original generator templates",
        "new_templates": "… new templates",
        "generic": 'Generic only ("Blerje materialesh mjekësore")',
    }
    for k, label in labels.items():
        lines.append(
            f"| {label} | {kw[k]['n']} | {_pct(kw[k]['accuracy'])} | {_pct(cl[k]['accuracy'])} |"
        )
    ck, cc = rep["clean_templates"]["keyword"], rep["clean_templates"]["classifier"]
    lines += [
        f"| Clean held-out templates, no variation | {ck['n']} | {_pct(ck['accuracy'])} | "
        f"{_pct(cc['accuracy'])} |",
    ]
    if "seen_templates" in rep:
        sk, sc = rep["seen_templates"]["keyword"], rep["seen_templates"]["classifier"]
        lines += [
            f"| *For contrast, the circular test: training templates, new variations* | {sk['n']} "
            f"| *{_pct(sk['accuracy'])}* | *{_pct(sc['accuracy'])}* |",
        ]
    lines += [
        "",
        f"Macro-F1 (non-generic): keyword {kw['non_generic']['macro_f1']:.3f}, classifier "
        f"{cl['non_generic']['macro_f1']:.3f}. The keyword rules found no keyword and fell back "
        f'to "Tjetër" on {_pct(rep["keyword_fell_back_to_default"])} of the test titles.',
        "",
        "**Paired comparison** (same titles):",
        f"- non-generic: classifier − keyword = {cmp_ng['difference'] * 100:+.1f} pp "
        f"(bootstrap 95% CI {cmp_ng['ci95'][0] * 100:+.1f} to {cmp_ng['ci95'][1] * 100:+.1f}); "
        f"only the classifier right on {cmp_ng['only_classifier_correct']}, only the rules "
        f"right on {cmp_ng['only_baseline_correct']}",
        f"- all: {cmp_all['difference'] * 100:+.1f} pp (CI {cmp_all['ci95'][0] * 100:+.1f} to "
        f"{cmp_all['ci95'][1] * 100:+.1f})",
        "",
        "## Per subsector (non-generic held-out titles)",
        "",
        "| Subsector | n | Keyword P / R | Classifier P / R |",
        "|---|---:|---:|---:|",
    ]
    for c in CODES:
        a, b = kw["non_generic"]["per_class"][c], cl["non_generic"]["per_class"][c]
        lines.append(
            f"| {NAMES[c]} | {a['support']} | {_pct(a['precision'])} / {_pct(a['recall'])} | "
            f"{_pct(b['precision'])} / {_pct(b['recall'])} |"
        )
    lines += [
        "",
        "## Confusion matrix: keyword rules (all held-out titles)",
        "",
        _matrix_md(kw["all"]["confusion"]),
        "",
        "## Confusion matrix: classifier (all held-out titles)",
        "",
        _matrix_md(cl["all"]["confusion"]),
        "",
        "## Per held-out template",
        "",
        "| Template | Subsector | n | Keyword | Classifier |",
        "|---|---|---:|---:|---:|",
    ]
    for t in rep["templates"]:
        lines.append(
            f"| {t['text']} | {NAMES[t['subsector']]} | {t['n']} | "
            f"{_pct(t['keyword_accuracy'])} | {_pct(t['classifier_accuracy'])} |"
        )
    lines += [
        "",
        "## How to read this",
        "",
        "- Generic titles carry no subsector information; no method can do better than "
        "guessing on them, so they cap the overall accuracy.",
        "- Both methods are tested on the same synthetic phrasings, written by the same team "
        "that wrote the rules and the variation step. Real titles will be messier; these "
        "numbers show the *relative* robustness to unseen phrasings, not real-world accuracy.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description="Evaluate the subsector classifier.")
    ap.add_argument("--corpus", type=Path, required=True)
    ap.add_argument("--report", type=Path, required=True, help="Markdown report to write")
    ap.add_argument("--json", type=Path, help="also write the full report as JSON")
    ap.add_argument("--title", default="Subsector classifier vs keyword rules")
    args = ap.parse_args()
    corpus = json.loads(args.corpus.read_text(encoding="utf-8"))
    _, rep = evaluate(corpus)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render_markdown(rep, args.title), encoding="utf-8", newline="\n")
    if args.json:
        args.json.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    kw, cl = rep["keyword"]["non_generic"], rep["classifier"]["non_generic"]
    print(
        f"{rep['model_version']}: held-out non-generic accuracy keyword {kw['accuracy']:.3f}, "
        f"classifier {cl['accuracy']:.3f} (n={kw['n']}); report {args.report}"
    )


if __name__ == "__main__":
    main()

"""Blind evaluation of the frozen risk model against the planted anomalies.

    python benchmark/evaluate.py [--scores data/scores/scores.json]
                                 [--answer-key data/benchmark/answer_key.json]
                                 [--report docs/benchmark/risk-model-benchmark.md]

Runs only after the model is frozen: it verifies benchmark/freeze.json (model version and
SHA-256 of the scores export) and stops if anything differs. This is the ONLY code that
reads the answer key. Its results must not be used to change the frozen model; a changed
model needs a new freeze and a new, separately reported evaluation.

Ranking: tenders are ordered by the app's 0–100 score (normalised within subsector);
ties are broken by the raw score, then by tender key.
"""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FREEZE = Path(__file__).with_name("freeze.json")

# Which red flag is the natural detector of each planted anomaly type (for diagnostics).
MATCHING_FLAGS = {
    "rigged_single_bid": ["single_bidder", "high_bid_ratio", "short_deadline"],
    "repeat_winner": ["repeat_winner"],
    "split_purchase": ["split_purchase"],
    "bid_rotation": [],  # no rotation flag yet (graph analysis, later in Phase 3)
    "negotiated_abuse": ["non_open_procedure"],
    "upheld_appeal_same_winner": ["upheld_appeal_institution"],
}
SUBSECTOR_NAMES = {
    "imazheria": "Imazheria",
    "laboratori": "Laboratori",
    "pediatria": "Pediatria",
    "onkologjia": "Onkologjia",
    "kardiologjia": "Kardiologjia",
    "anestezi_reanimacion": "Anestezi",
    "kirurgjia_sallat": "Kirurgjia",
    "ilacet_pergjithshme": "Ilaçet",
    "tjeter": "Tjetër",
}


def verify_freeze(scores_path: Path) -> dict:
    if not FREEZE.exists():
        raise SystemExit("No benchmark/freeze.json: freeze the model before evaluating.")
    manifest = json.loads(FREEZE.read_text(encoding="utf-8"))
    raw = scores_path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != manifest["scores_sha256"]:
        raise SystemExit(
            f"Scores file does not match the freeze ({digest[:12]}… vs "
            f"{manifest['scores_sha256'][:12]}…). Refusing to evaluate."
        )
    scores = json.loads(raw)
    if scores["model_version"] != manifest["model_version"]:
        raise SystemExit("Model version differs from the freeze. Refusing to evaluate.")
    return {"manifest": manifest, "scores": scores}


def ranking(rows: list[dict], key: str) -> list[str]:
    tie = "raw_score" if key == "score" else "score"
    return [r["tender"] for r in sorted(rows, key=lambda r: (-r[key], -r[tie], r["tender"]))]


def auc(order: list[str], positives: set[str]) -> float | None:
    """Probability that a random positive ranks above a random negative (Mann–Whitney)."""
    n_pos = len(positives)
    n_neg = len(order) - n_pos
    if n_pos == 0 or n_neg == 0:
        return None
    rank_sum = sum(i for i, t in enumerate(reversed(order), 1) if t in positives)
    return (rank_sum - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg)


def evaluate(scores: dict, key: dict) -> dict:
    rows = scores["scores"]
    by_key = {r["tender"]: r for r in rows}
    n = len(rows)
    types: dict[str, set[str]] = defaultdict(set)
    for a in key["anomalies"]:
        types[a["type"]].update(a["tenders"])
    planted = set().union(*types.values())
    missing = planted - set(by_key)
    if missing:
        raise SystemExit(f"{len(missing)} planted tenders are not in the scores export.")

    ks = sorted({50, 100, 200, len(planted), n // 10})
    out = {
        "n_tenders": n,
        "n_planted": len(planted),
        "base_rate": len(planted) / n,
        "ks": ks,
        "rankings": {},
    }
    for name in ("score", "rule_component", "anomaly_component"):
        order = ranking(rows, name)
        pos = {t: i for i, t in enumerate(order)}
        res = {
            "precision_at_k": {k: len(set(order[:k]) & planted) / k for k in ks},
            "recall_at_k": {k: len(set(order[:k]) & planted) / len(planted) for k in ks},
            "auc": auc(order, planted),
            "per_type": {},
        }
        k_main, k10 = len(planted), n // 10
        for t, members in sorted(types.items()):
            res["per_type"][t] = {
                "tenders": len(members),
                "recall_at_planted_k": len(set(order[:k_main]) & members) / len(members),
                "recall_at_top10pct": len(set(order[:k10]) & members) / len(members),
                "median_rank_pct": sorted(pos[m] / n for m in members)[len(members) // 2] * 100,
                "auc": auc(order, members),
            }
        out["rankings"][name] = res

    flag_hits = {}
    for t, members in sorted(types.items()):
        flags = MATCHING_FLAGS.get(t, [])
        fired = [m for m in members if set(by_key[m]["flags"]) & set(flags)]
        flag_hits[t] = {"flags": flags, "share": len(fired) / len(members) if flags else None}
    out["flag_hits"] = flag_hits
    base_flag_rates = Counter(f for r in rows for f in r["flags"])
    out["flag_base_rates"] = {f: c / n for f, c in sorted(base_flag_rates.items())}

    truth = key["subsector_truth"]
    pairs = [(truth[r["tender"]], r["subsector"]) for r in rows if r["tender"] in truth]
    labels = sorted({p for p, _ in pairs} | {q for _, q in pairs})
    conf = {a: Counter() for a in labels}
    for a, b in pairs:
        conf[a][b] += 1
    out["subsector"] = {
        "accuracy": sum(a == b for a, b in pairs) / len(pairs),
        "labels": labels,
        "confusion": {a: dict(conf[a]) for a in labels},
        "recall": {a: conf[a][a] / max(1, sum(conf[a].values())) for a in labels},
    }
    return out


def pct(x: float | None) -> str:
    return "—" if x is None else f"{100 * x:.1f}%"


def report_md(res: dict, manifest: dict) -> str:
    s = res["rankings"]["score"]
    lines = [
        "# Risk model: blind benchmark on the synthetic data",
        "",
        f"_Generated {datetime.now(UTC):%d.%m.%Y %H:%M} UTC by `benchmark/evaluate.py`._",
        "",
        f"- **Model:** `{manifest['model_version']}`, frozen {manifest['frozen_at']} at commit "
        f"`{manifest['model_code_commit'][:8]}` "
        f"(scores SHA-256 `{manifest['scores_sha256'][:16]}…`, verified).",
        f"- **Data:** {res['n_tenders']} synthetic tenders. **{res['n_planted']} planted anomalous "
        f"tenders** ({pct(res['base_rate'])}), so a random ranking has precision ≈ "
        f"{pct(res['base_rate'])}.",
        "- The model was built and frozen without reading the answer key. This report was "
        "produced afterwards and was not used to change the model.",
        "",
        "## Precision and recall at k (ranking by the 0–100 score)",
        "",
        "| k | Precision@k | Recall@k | Lift over random |",
        "|---|---|---|---|",
    ]
    for k in res["ks"]:
        p = s["precision_at_k"][k]
        lines.append(
            f"| {k} | {pct(p)} | {pct(s['recall_at_k'][k])} | {p / res['base_rate']:.1f}× |"
        )
    lines += [
        "",
        f"AUC (planted vs. not planted): **{s['auc']:.3f}** (0.5 = random).",
        "",
        "## Per anomaly type",
        "",
        f"Recall at k = {res['n_planted']} (the number of planted tenders) and in the top "
        "10%; median rank as a percentage of the list (lower = ranked higher); AUC per "
        "type; share of the type's tenders where its matching red flag fired.",
        "",
        "| Type | Tenders | Recall@k | Recall top 10% | Median rank | AUC | Matching flag fired |",
        "|---|---|---|---|---|---|---|",
    ]
    for t, v in s["per_type"].items():
        fh = res["flag_hits"][t]
        flag = (
            "no flag yet"
            if fh["share"] is None
            else f"{pct(fh['share'])} ({', '.join(fh['flags'])})"
        )
        lines.append(
            f"| {t} | {v['tenders']} | {pct(v['recall_at_planted_k'])} | "
            f"{pct(v['recall_at_top10pct'])} | {v['median_rank_pct']:.0f}% | "
            f"{v['auc']:.2f} | {flag} |"
        )
    lines += [
        "",
        "Base rate of each flag over all tenders: "
        + ", ".join(f"`{f}` {pct(r)}" for f, r in res["flag_base_rates"].items()),
        "",
    ]

    lines += [
        "## Diagnostics: the two components on their own",
        "",
        "Same frozen outputs, ranked by one component only. Not a different model, just "
        "a way to see where the signal comes from.",
        "",
        "| Ranking | Precision@" + str(res["n_planted"]) + " | Recall top 10% | AUC |",
        "|---|---|---|---|",
    ]
    k10 = res["n_tenders"] // 10
    for name in ("score", "rule_component", "anomaly_component"):
        r = res["rankings"][name]
        lines.append(
            f"| {name} | {pct(r['precision_at_k'][res['n_planted']])} | "
            f"{pct(r['recall_at_k'][k10])} | {r['auc']:.3f} |"
        )
    sub = res["subsector"]
    lines += [
        "",
        "## Subsector rules vs. true subsector",
        "",
        f"Accuracy of the keyword/CPV rules: **{pct(sub['accuracy'])}**. Rows = true, "
        "columns = assigned.",
        "",
        "| true \\ assigned | "
        + " | ".join(SUBSECTOR_NAMES.get(x, x) for x in sub["labels"])
        + " | Recall |",
        "|---|" + "---|" * (len(sub["labels"]) + 1),
    ]
    for a in sub["labels"]:
        lines.append(
            f"| {SUBSECTOR_NAMES.get(a, a)} | "
            + " | ".join(str(sub["confusion"][a].get(b, 0)) for b in sub["labels"])
            + f" | {pct(sub['recall'][a])} |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--scores", type=Path, default=ROOT / "data/scores/scores.json")
    ap.add_argument("--answer-key", type=Path, default=ROOT / "data/benchmark/answer_key.json")
    ap.add_argument("--report", type=Path, default=ROOT / "docs/benchmark/risk-model-benchmark.md")
    args = ap.parse_args()
    frozen = verify_freeze(args.scores)  # before touching the answer key
    key = json.loads(args.answer_key.read_text(encoding="utf-8"))
    res = evaluate(frozen["scores"], key)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(report_md(res, frozen["manifest"]), encoding="utf-8")
    s = res["rankings"]["score"]
    print(
        f"planted {res['n_planted']}/{res['n_tenders']} | precision@{res['n_planted']} "
        f"{pct(s['precision_at_k'][res['n_planted']])} | AUC {s['auc']:.3f} | report {args.report}"
    )


if __name__ == "__main__":
    main()

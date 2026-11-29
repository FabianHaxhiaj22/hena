"""Blind evaluation of the frozen risk model against the planted anomalies.

    python benchmark/evaluate.py [--scores data/scores/scores.json]
                                 [--answer-key data/benchmark/answer_key.json]
                                 [--report docs/benchmark/risk-model-benchmark.md]
                                 [--freeze benchmark/freeze.json]
                                 [--rule-type fake_competition --dataset <dataset.json>]
                                 [--title "..."]

``--rule-type`` names anomaly types that are detectable by a rule *by construction*
(e.g. fake competition: sister companies bidding in one tender). Their tenders are left
out of the headline numbers and reported in a separate section; with ``--dataset`` the
section also shows how the rule itself does.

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
    "fake_competition": [],  # shared owners: not a v1 input (graph signal, risk model v2)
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


def verify_freeze(scores_path: Path, freeze_path: Path | None = None) -> dict:
    freeze_path = freeze_path or FREEZE
    if not freeze_path.exists():
        raise SystemExit(f"No {freeze_path.name}: freeze the model before evaluating.")
    manifest = json.loads(freeze_path.read_text(encoding="utf-8"))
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


def shared_owner_tenders(dataset: dict) -> set[str]:
    """Tenders in which two bidders share at least one owner (the fake-competition rule)."""
    owners = {c["key"]: set(c.get("owners", [])) for c in dataset["companies"]}
    hits = set()
    for t in dataset["tenders"]:
        bidders = sorted({b["company"] for b in t["bids"]})
        if any(owners[a] & owners[b] for i, a in enumerate(bidders) for b in bidders[i + 1 :]):
            hits.add(t["key"])
    return hits


def evaluate(
    scores: dict, key: dict, rule_types: tuple[str, ...] = (), dataset: dict | None = None
) -> dict:
    all_rows = scores["scores"]
    by_key = {r["tender"]: r for r in all_rows}
    all_types: dict[str, set[str]] = defaultdict(set)
    for a in key["anomalies"]:
        all_types[a["type"]].update(a["tenders"])
    missing = set().union(*all_types.values()) - set(by_key)
    if missing:
        raise SystemExit(f"{len(missing)} planted tenders are not in the scores export.")

    # Types detectable by a rule by construction stay outside the headline numbers.
    by_rule = {t: m for t, m in all_types.items() if t in rule_types}
    excluded = set().union(*by_rule.values()) if by_rule else set()
    rows = [r for r in all_rows if r["tender"] not in excluded]
    types = {t: m for t, m in all_types.items() if t not in rule_types}
    n = len(rows)
    planted = set().union(*types.values())

    ks = sorted({k for k in (50, 100, 200, len(planted), max(1, n // 10)) if k > 0})
    out = {
        "n_tenders": n,
        "n_planted": len(planted),
        "base_rate": len(planted) / n,
        "ks": ks,
        "rankings": {},
        "n_excluded": len(excluded),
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
        k_main, k10 = len(planted), max(1, n // 10)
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

    # Rule-detectable types: how the model ranks them in the full list, and the rule itself.
    full = ranking(all_rows, "score")
    full_pos = {t: i for i, t in enumerate(full)}
    n_all = len(all_rows)
    rule_hits = shared_owner_tenders(dataset) if dataset is not None else None
    out["by_rule"] = {}
    for t, members in sorted(by_rule.items()):
        ranks = sorted(full_pos[m] / n_all for m in members)
        entry = {
            "tenders": len(members),
            "model_recall_top10pct": len(set(full[: n_all // 10]) & members) / len(members),
            "model_median_rank_pct": ranks[len(members) // 2] * 100,
            "model_auc": auc(full, members),
        }
        if rule_hits is not None:
            entry["rule_recall"] = len(rule_hits & members) / len(members)
            entry["rule_precision"] = (
                len(rule_hits & members) / len(rule_hits) if rule_hits else None
            )
        out["by_rule"][t] = entry

    truth = key["subsector_truth"]
    pairs = [(truth[r["tender"]], r["subsector"]) for r in all_rows if r["tender"] in truth]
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


def report_md(
    res: dict,
    manifest: dict,
    title: str = "Risk model: blind benchmark on the synthetic data",
    include_subsector: bool = True,
) -> str:
    s = res["rankings"]["score"]
    lines = [
        f"# {title}",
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
    ]
    if manifest.get("dataset_seed_fingerprint"):
        lines.append(
            f"- **Dataset:** seed fingerprint `{manifest['dataset_seed_fingerprint']}`, checked "
            "against the answer key."
        )
    if res["n_excluded"]:
        lines.append(
            f"- **{res['n_excluded']} tenders of a type detectable by rule, by construction** are "
            "left out of all headline numbers; see the last section."
        )
    lines += [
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
    k10 = max(1, res["n_tenders"] // 10)
    for name in ("score", "rule_component", "anomaly_component"):
        r = res["rankings"][name]
        lines.append(
            f"| {name} | {pct(r['precision_at_k'][res['n_planted']])} | "
            f"{pct(r['recall_at_k'][k10])} | {r['auc']:.3f} |"
        )
    sub = res["subsector"]
    if include_subsector:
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
    if res["by_rule"]:
        lines += [
            "",
            "## Detectable by rule, by construction (outside the headline numbers)",
            "",
            "Every tender where companies with a shared owner bid against each other is planted "
            "fake competition (legitimate holdings never compete, by assumption), so a rule that "
            "reads the ownership data finds them all. This checks the data chain, not a detection "
            "method. Model columns: how the frozen model ranks these tenders in the full list "
            "(it has no ownership input).",
            "",
            "| Type | Tenders | Model: recall top 10% | Model: median rank | Model: AUC "
            "| Rule: recall | Rule: precision |",
            "|---|---|---|---|---|---|---|",
        ]
        for t, v in res["by_rule"].items():
            lines.append(
                f"| {t} | {v['tenders']} | {pct(v['model_recall_top10pct'])} | "
                f"{v['model_median_rank_pct']:.0f}% | {v['model_auc']:.2f} | "
                f"{pct(v.get('rule_recall'))} | {pct(v.get('rule_precision'))} |"
            )
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--scores", type=Path, default=ROOT / "data/scores/scores.json")
    ap.add_argument("--answer-key", type=Path, default=ROOT / "data/benchmark/answer_key.json")
    ap.add_argument("--report", type=Path, default=ROOT / "docs/benchmark/risk-model-benchmark.md")
    ap.add_argument("--freeze", type=Path, default=None, help="default: benchmark/freeze.json")
    ap.add_argument("--rule-type", action="append", default=[], help="see the module docstring")
    ap.add_argument("--dataset", type=Path, help="dataset file, for the rule section")
    ap.add_argument("--title", default="Risk model: blind benchmark on the synthetic data")
    ap.add_argument(
        "--no-subsector", action="store_true", help="leave out the subsector confusion matrix"
    )
    args = ap.parse_args()
    frozen = verify_freeze(args.scores, args.freeze)  # before touching the answer key
    key = json.loads(args.answer_key.read_text(encoding="utf-8"))
    expected = frozen["manifest"].get("dataset_seed_fingerprint")
    if expected and key.get("seed_fingerprint") != expected:
        raise SystemExit("The answer key belongs to another dataset than the frozen scores.")
    dataset = json.loads(args.dataset.read_text(encoding="utf-8")) if args.dataset else None
    res = evaluate(frozen["scores"], key, tuple(args.rule_type), dataset)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(
        report_md(res, frozen["manifest"], args.title, not args.no_subsector), encoding="utf-8"
    )
    s = res["rankings"]["score"]
    print(
        f"planted {res['n_planted']}/{res['n_tenders']} | precision@{res['n_planted']} "
        f"{pct(s['precision_at_k'][res['n_planted']])} | AUC {s['auc']:.3f} | report {args.report}"
    )


if __name__ == "__main__":
    main()

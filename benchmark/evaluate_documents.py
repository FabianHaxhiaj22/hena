"""Evaluate document extraction (rules and LLM) against the generator's known values.

    # 1. freeze the exports BEFORE the truth is read (commit the freeze file)
    python benchmark/evaluate_documents.py freeze --documents data/synthetic/documents_v3.1.json \\
        --run rules=data/scores/documents_rules_v3.1.json \\
        --run llm=data/scores/documents_llm_v3.1.json \\
        --out benchmark/freeze_documents_v3.1.json
    # 2. evaluate once
    python benchmark/evaluate_documents.py evaluate --freeze benchmark/freeze_documents_v3.1.json \\
        --truth data/benchmark/documents_truth_v3.1.json \\
        --report docs/benchmark/document-extraction-v3.1.md

``evaluate`` verifies every export against the freeze (SHA-256) and that the truth file
belongs to the frozen documents before it reads the truth. This is the only code that
reads the document truth.

Per mode: quantity and unit exactly right, derived unit price right (within 0.5%),
tailored-requirement detection per document (precision, recall), the named brand, and
each split by phrasing group: ``dev`` (written together with the rule-based extractor)
and ``held_out`` (written after it was committed). A document the mode could not analyse
(e.g. the LLM call failed) counts as wrong, and coverage is reported separately.
"""

import argparse
import hashlib
import json
import subprocess
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_head() -> str:
    return subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT
    ).stdout.strip()


def cmd_freeze(args) -> None:
    docs = json.loads(Path(args.documents).read_text(encoding="utf-8"))
    runs = {}
    for spec in args.run:
        name, path = spec.split("=", 1)
        body = json.loads(Path(path).read_text(encoding="utf-8"))
        runs[name] = {
            "export": path,
            "sha256": sha256(Path(path)),
            "model_versions": body["model_versions"],
            "summary": body["summary"],
        }
    freeze = {
        "frozen_at": datetime.now(UTC).strftime("%Y-%m-%d %H:%M"),
        "code_commit": git_head(),
        "documents": args.documents,
        "documents_fingerprint": docs["meta"]["seed_fingerprint"],
        "phrasing_groups": docs["meta"]["phrasing_groups"],
        "runs": runs,
    }
    Path(args.out).write_text(json.dumps(freeze, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"froze {list(runs)} -> {args.out}")


def _group(phrasing: str, groups: dict[str, set[str]]) -> str:
    return next((g for g, ids in groups.items() if phrasing in ids), "?")


def phrasing_groups() -> dict[str, dict[str, set[str]]]:
    import sys

    sys.path.insert(0, str(ROOT))
    from synthetic import documents as D

    return {
        kind: {g: {p for p, _ in D.PHRASINGS[g][kind]} for g in D.PHRASINGS}
        for kind in ("quantity", "tailored", "neutral")
    }


def score_run(analyses: dict[str, dict], truth: dict[str, dict], groups: dict) -> dict:
    rows = defaultdict(Counter)
    tailored_by = Counter()
    tailored_hit = Counter()
    neutral_fp = Counter()
    neutral_n = Counter()
    for key, t in truth.items():
        a = analyses.get(key) or {}
        covered = a.get("mode") in {"rules", "llm"}
        g = _group(t["quantity_phrasing"], groups["quantity"])
        for bucket in ("all", g, "covered" if covered else None):
            if bucket is None:
                continue
            r = rows[bucket]
            r["n"] += 1
            r["covered"] += covered
            q_ok = covered and a.get("quantity") is not None and a["quantity"] == t["quantity"]
            r["quantity"] += q_ok
            r["unit"] += q_ok and a.get("unit") == t["unit"]
            if q_ok and a.get("unit_price"):
                r["unit_price"] += 1  # same quantity, same winning bid: same price
            elif covered and a.get("unit_price") and a.get("quantity"):
                winning = a["unit_price"] * a["quantity"]
                true_price = winning / t["quantity"]
                r["unit_price"] += abs(a["unit_price"] - true_price) <= 0.005 * true_price
        detected = covered and bool(a.get("tailored"))
        tg = (
            "+".join(sorted({_group(i, groups["tailored"]) for i in t["tailored_phrasings"]}))
            or "none"
        )
        for bucket in ("all", tg if t["tailored"] else None):
            if bucket is None:
                continue
            r = rows[f"tailored:{bucket}"]
            r["tp"] += t["tailored"] and detected
            r["fn"] += t["tailored"] and not detected
            r["fp"] += (not t["tailored"]) and detected
            r["tn"] += (not t["tailored"]) and not detected
        if t["tailored"]:
            for pid in t["tailored_phrasings"]:
                tailored_by[pid] += 1
                tailored_hit[pid] += detected
            if t["brands"] and detected:
                rows["brand"]["n"] += 1
                rows["brand"]["ok"] += bool(set(t["brands"]) & set(a.get("brands") or []))
        else:
            for pid in t["neutral_phrasings"]:
                neutral_n[pid] += 1
                neutral_fp[pid] += detected
    return {
        "rows": {k: dict(v) for k, v in rows.items()},
        "tailored_recall_by_phrasing": {
            p: [tailored_hit[p], tailored_by[p]] for p in sorted(tailored_by)
        },
        "false_positive_by_neutral_phrasing": {
            p: [neutral_fp[p], neutral_n[p]] for p in sorted(neutral_n)
        },
    }


def _p(a: int, b: int) -> str:
    return "–" if not b else f"{a / b * 100:.1f}%"


def render(results: dict, freeze: dict, groups: dict) -> str:
    names = list(results)
    lines = [
        "# Document extraction: rules vs LLM on synthetic criteria documents",
        "",
        "*Generated by `benchmark/evaluate_documents.py`. The exports were frozen "
        f"(`{freeze['code_commit']}`, {freeze['frozen_at']}) before the document truth was read; "
        "this script read it once.*",
        "",
        f"- Documents: `{freeze['documents']}` (fingerprint `{freeze['documents_fingerprint']}`), "
        f"phrasing groups {', '.join(freeze['phrasing_groups'])}",
    ]
    for n in names:
        r = freeze["runs"][n]
        lines.append(
            f"- **{n}**: `{', '.join(r['model_versions'])}`; modes {r['summary']['modes']}"
            + (
                f"; fallbacks {r['summary']['fallback_reasons']}"
                if r["summary"].get("fallback_reasons")
                else ""
            )
        )
    lines += [
        "",
        "`dev` phrasings were written together with the rule-based extractor; `held_out` "
        "phrasings were written after it was committed and never used to develop it.",
        "",
        "## Quantity, unit and derived unit price",
        "",
        "| Documents | n | "
        + " | ".join(f"{n}: quantity / unit / unit price" for n in names)
        + " |",
        "|---|---:|" + "---:|" * len(names),
    ]
    for bucket, label in (
        ("all", "All"),
        ("dev", "dev phrasings"),
        ("held_out", "held-out"),
        ("covered", "Analysed by the mode itself (excl. failed calls)"),
    ):
        cells = []
        n_docs = 0
        for n in names:
            r = results[n]["rows"].get(bucket, {})
            n_docs = r.get("n", 0)
            cells.append(
                f"{_p(r.get('quantity', 0), n_docs)} / {_p(r.get('unit', 0), n_docs)} / "
                f"{_p(r.get('unit_price', 0), n_docs)}"
            )
        lines.append(f"| {label} | {n_docs} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "Coverage (documents the mode analysed itself): "
        + ", ".join(
            f"{n} {_p(results[n]['rows']['all'].get('covered', 0), results[n]['rows']['all']['n'])}"
            for n in names
        ),
        "",
        "## Tailored requirements (per document)",
        "",
        "| Mode | TP | FP | FN | TN | Precision | Recall |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for n in names:
        r = results[n]["rows"]["tailored:all"]
        tp, fp, fn, tn = (r.get(k, 0) for k in ("tp", "fp", "fn", "tn"))
        lines.append(f"| {n} | {tp} | {fp} | {fn} | {tn} | {_p(tp, tp + fp)} | {_p(tp, tp + fn)} |")
    lines += [
        "",
        "Recall by the phrasing group of the tailored lines:",
        "",
        "| Tailored lines from | " + " | ".join(names) + " |",
        "|---|" + "---:|" * len(names),
    ]
    buckets = sorted({k for n in names for k in results[n]["rows"] if k.startswith("tailored:")})
    for b in buckets:
        if b == "tailored:all":
            continue
        cells = []
        for n in names:
            r = results[n]["rows"].get(b, {})
            cells.append(f"{r.get('tp', 0)}/{r.get('tp', 0) + r.get('fn', 0)}")
        lines.append(f"| {b.split(':', 1)[1]} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "Per tailored phrasing (detected / documents) and false positives per legitimate "
        "phrasing (flagged / untailored documents containing it):",
        "",
        "| Phrasing | group | " + " | ".join(names) + " |",
        "|---|---|" + "---:|" * len(names),
    ]
    all_t = sorted({p for n in names for p in results[n]["tailored_recall_by_phrasing"]})
    for p in all_t:
        cells = [
            "{}/{}".format(*results[n]["tailored_recall_by_phrasing"].get(p, [0, 0])) for n in names
        ]
        lines.append(
            f"| `{p}` (tailored) | {_group(p, groups['tailored'])} | " + " | ".join(cells) + " |"
        )
    all_n = sorted({p for n in names for p in results[n]["false_positive_by_neutral_phrasing"]})
    for p in all_n:
        cells = [
            "{} FP / {}".format(*results[n]["false_positive_by_neutral_phrasing"].get(p, [0, 0]))
            for n in names
        ]
        lines.append(
            f"| `{p}` (legitimate) | {_group(p, groups['neutral'])} | " + " | ".join(cells) + " |"
        )
    lines += ["", "Named brand right, among correctly detected documents that name one:", ""]
    for n in names:
        r = results[n]["rows"].get("brand", {})
        lines.append(f"- {n}: {_p(r.get('ok', 0), r.get('n', 0))} ({r.get('n', 0)} documents)")
    lines.append("")
    return "\n".join(lines)


def cmd_evaluate(args) -> None:
    freeze = json.loads(Path(args.freeze).read_text(encoding="utf-8"))
    runs = {}
    for name, r in freeze["runs"].items():
        path = Path(r["export"])
        if sha256(path) != r["sha256"]:
            raise SystemExit(f"{name}: {path} does not match the freeze. Refusing to evaluate.")
        body = json.loads(path.read_text(encoding="utf-8"))
        runs[name] = {a["document"]: a for a in body["analyses"]}
    truth_file = json.loads(Path(args.truth).read_text(encoding="utf-8"))  # read once, here
    if truth_file["seed_fingerprint"] != freeze["documents_fingerprint"]:
        raise SystemExit("The truth file belongs to other documents than the frozen ones.")
    groups = phrasing_groups()
    truth = truth_file["documents"]
    results = {name: score_run(a, truth, groups) for name, a in runs.items()}
    md = render(results, freeze, groups)
    Path(args.report).write_text(md, encoding="utf-8", newline="\n")
    for name, res in results.items():
        r, t = res["rows"]["all"], res["rows"]["tailored:all"]
        print(
            f"{name}: quantity {_p(r['quantity'], r['n'])}, tailored P "
            f"{_p(t.get('tp', 0), t.get('tp', 0) + t.get('fp', 0))} R "
            f"{_p(t.get('tp', 0), t.get('tp', 0) + t.get('fn', 0))}"
        )
    print(f"report: {args.report}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("freeze")
    f.add_argument("--documents", required=True)
    f.add_argument("--run", action="append", required=True, help="name=export.json")
    f.add_argument("--out", required=True)
    e = sub.add_parser("evaluate")
    e.add_argument("--freeze", required=True)
    e.add_argument("--truth", required=True)
    e.add_argument("--report", required=True)
    args = ap.parse_args()
    cmd_freeze(args) if args.cmd == "freeze" else cmd_evaluate(args)


if __name__ == "__main__":
    main()

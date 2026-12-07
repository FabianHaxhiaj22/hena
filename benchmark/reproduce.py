"""Check that a frozen model still reproduces its frozen outputs exactly.

    python benchmark/reproduce.py <new export> <frozen export> <freeze manifest>

First verifies the frozen export against its freeze manifest (SHA-256 and model version),
then compares the new export with it: the same model version and configuration, and for
every tender the same subsector, score, raw score, components and fired indicators. Only
``generated_at`` may differ (the time of the run). Reads no answer key.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

FIELDS = ("subsector", "score", "raw_score", "rule_component", "anomaly_component", "flags")


def load_frozen(scores: Path, freeze: Path) -> dict:
    manifest = json.loads(freeze.read_text(encoding="utf-8"))
    raw = scores.read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest["scores_sha256"]:
        raise SystemExit(f"{scores} does not match {freeze}: not the frozen export.")
    out = json.loads(raw)
    if out["model_version"] != manifest["model_version"]:
        raise SystemExit("Model version differs from the freeze.")
    return out


def differences(new: dict, frozen: dict) -> list[str]:
    problems = []
    if new["model_version"] != frozen["model_version"]:
        problems.append(f"model version {new['model_version']} != {frozen['model_version']}")
    if new["config"] != frozen["config"]:
        problems.append("configuration differs")
    a = {r["tender"]: r for r in new["scores"]}
    b = {r["tender"]: r for r in frozen["scores"]}
    if set(a) != set(b):
        problems.append(f"tenders differ ({len(set(a) ^ set(b))} not in both)")
    for key in sorted(set(a) & set(b)):
        for f in FIELDS:
            if a[key].get(f) != b[key].get(f):
                problems.append(f"{key}: {f} {a[key].get(f)!r} != {b[key].get(f)!r}")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("new", type=Path)
    ap.add_argument("frozen", type=Path)
    ap.add_argument("freeze", type=Path)
    args = ap.parse_args(argv)
    frozen = load_frozen(args.frozen, args.freeze)
    new = json.loads(args.new.read_text(encoding="utf-8"))
    problems = differences(new, frozen)
    n = len(frozen["scores"])
    if problems:
        print(f"NOT reproduced: {len(problems)} differences, e.g.")
        for p in problems[:10]:
            print("  " + p)
        return 1
    print(f"reproduced exactly: {frozen['model_version']}, {n} tenders, every field equal")
    return 0


if __name__ == "__main__":
    sys.exit(main())

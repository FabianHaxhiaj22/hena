"""Freeze the risk model's outputs BEFORE the blind evaluation.

    python benchmark/freeze.py data/scores/scores.json

Writes benchmark/freeze.json with the model version, its configuration, the git commit
of the model code and the SHA-256 of the scores export. Commit that file. The evaluation
(benchmark/evaluate.py) refuses to run on scores that don't match it, so the model can't
be changed after the answer key has been seen without it showing.

Replication of an already frozen model on another dataset:

    python benchmark/freeze.py data/scores/scores_v2.json \\
        --out benchmark/freeze_v1_on_v2.json --expect-model benchmark/freeze.json \\
        --dataset data/synthetic/dataset_v2.json

``--expect-model`` refuses unless the model version and configuration are exactly those
of the given freeze. ``--dataset`` records the dataset's seed fingerprint (from its
metadata, not from any answer key); the evaluation checks the answer key against it.

This script does not read the answer key.
"""

import argparse
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FREEZE = Path(__file__).with_name("freeze.json")
# Code the risk model's outputs depend on (v2 uses the graph's rotation and owner code).
MODEL_CODE = ("backend/app/risk", "backend/app/graph")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("scores", nargs="?", default="data/scores/scores.json")
    ap.add_argument("--out", type=Path, default=FREEZE)
    ap.add_argument("--expect-model", type=Path, help="earlier freeze the model must equal")
    ap.add_argument("--dataset", type=Path, help="dataset whose seed fingerprint to record")
    args = ap.parse_args(argv)

    scores_path = Path(args.scores)
    raw = scores_path.read_bytes()
    scores = json.loads(raw)
    if args.expect_model:
        ref = json.loads(args.expect_model.read_text(encoding="utf-8"))
        if scores["model_version"] != ref["model_version"] or scores["config"] != ref["config"]:
            raise SystemExit(
                f"Model {scores['model_version']} differs from the frozen "
                f"{ref['model_version']}: this is not a replication."
            )
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()
    dirty = subprocess.run(
        ["git", "status", "--porcelain", "--", *MODEL_CODE],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    if dirty:
        raise SystemExit(
            f"Uncommitted changes in {' or '.join(MODEL_CODE)}: commit the model first."
        )
    manifest = {
        "frozen_at": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "model_version": scores["model_version"],
        "model_code_commit": commit,
        "scores_file": scores_path.as_posix(),
        "scores_sha256": hashlib.sha256(raw).hexdigest(),
        "tenders_scored": len(scores["scores"]),
        "config": scores["config"],
        "note": "Frozen before the answer key was read. benchmark/evaluate.py checks this.",
    }
    if args.expect_model:
        manifest["replicates"] = args.expect_model.as_posix()
    if args.dataset:
        meta = json.loads(args.dataset.read_text(encoding="utf-8"))["meta"]
        manifest["dataset_file"] = args.dataset.as_posix()
        manifest["dataset_seed_fingerprint"] = meta["seed_fingerprint"]
    args.out.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"frozen {manifest['model_version']} ({manifest['tenders_scored']} tenders) "
        f"sha256={manifest['scores_sha256'][:16]}… at commit {commit[:8]} -> {args.out}"
    )


if __name__ == "__main__":
    main()

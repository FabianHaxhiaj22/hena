"""Freeze the risk model's outputs BEFORE the blind evaluation.

    python benchmark/freeze.py data/scores/scores.json

Writes benchmark/freeze.json with the model version, its configuration, the git commit
of the model code and the SHA-256 of the scores export. Commit that file. The evaluation
(benchmark/evaluate.py) refuses to run on scores that don't match it, so the model can't
be changed after the answer key has been seen without it showing.

This script does not read the answer key.
"""

import hashlib
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FREEZE = Path(__file__).with_name("freeze.json")


def main(argv: list[str]) -> None:
    scores_path = Path(argv[0] if argv else "data/scores/scores.json")
    raw = scores_path.read_bytes()
    scores = json.loads(raw)
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()
    dirty = subprocess.run(
        ["git", "status", "--porcelain", "--", "backend/app/risk"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    if dirty:
        raise SystemExit("Uncommitted changes in backend/app/risk: commit the model first.")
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
    FREEZE.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"frozen {manifest['model_version']} ({manifest['tenders_scored']} tenders) "
        f"sha256={manifest['scores_sha256'][:16]}… at commit {commit[:8]}"
    )


if __name__ == "__main__":
    main(sys.argv[1:])

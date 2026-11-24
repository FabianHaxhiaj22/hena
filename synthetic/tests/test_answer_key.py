"""The benchmark answer key is separate and the scoring code can never read it."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_dataset_carries_no_answers(dataset):
    assert "anomalies" not in dataset and "subsector_truth" not in dataset
    for t in dataset["tenders"]:
        assert not any(k.startswith("_") for k in t), t["key"]


def test_answer_key_covers_planted_types(answer_key):
    kinds = set(answer_key["anomaly_counts"])
    assert {
        "rigged_single_bid",
        "repeat_winner",
        "split_purchase",
        "bid_rotation",
        "negotiated_abuse",
        "upheld_appeal_same_winner",
    } <= kinds
    planted = {k for a in answer_key["anomalies"] for k in a["tenders"]}
    assert 0.02 < len(planted) / len(answer_key["subsector_truth"]) < 0.12


def test_no_backend_or_pipeline_code_reads_the_answer_key():
    pattern = re.compile(r"answer_key|data/benchmark|/benchmark|subsector_truth")
    offenders = []
    for folder in ("backend/app", "pipeline/hena_pipeline", "frontend/src"):
        for p in (ROOT / folder).rglob("*"):
            if p.suffix in {".py", ".ts", ".tsx"}:
                text = p.read_text(encoding="utf-8")
                # The loader may *refuse* an answer key, so its guard is the only allowed mention.
                if p.name == "synthetic_load.py":
                    text = text.replace('"subsector_truth" in data', "")
                if pattern.search(text):
                    offenders.append(str(p.relative_to(ROOT)))
    assert offenders == []


def test_backend_container_cannot_see_the_answer_key():
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "benchmark" not in compose
    assert "./data/synthetic:/data/synthetic:ro" in compose


def test_answer_key_must_live_apart_from_the_dataset(tmp_path, monkeypatch):
    import sys

    from synthetic import generate as g

    monkeypatch.setenv("HENA_SYNTH_SEED", "x")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "g",
            "--out",
            str(tmp_path / "d.json"),
            "--answer-key",
            str(tmp_path / "k.json"),
            "--scale",
            "0.01",
        ],
    )
    with pytest.raises(SystemExit, match="must not live next to"):
        g.main()


def test_generator_requires_secret_seed(monkeypatch):
    import sys

    from synthetic import generate as g

    monkeypatch.delenv("HENA_SYNTH_SEED", raising=False)
    monkeypatch.setattr(sys, "argv", ["g"])
    with pytest.raises(SystemExit, match="HENA_SYNTH_SEED"):
        g.main()

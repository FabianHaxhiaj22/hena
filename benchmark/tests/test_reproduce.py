"""benchmark/reproduce.py: a frozen export is compared field by field (no answer key)."""

import hashlib
import json

import pytest

from benchmark import reproduce


def _export(tmp_path, name, scores, version="risk-2.0-x", generated="2026-12-07 10:00"):
    body = json.dumps(
        {"model_version": version, "config": {"a": 1}, "generated_at": generated, "scores": scores}
    )
    path = tmp_path / name
    path.write_text(body, encoding="utf-8")
    return path, hashlib.sha256(body.encode()).hexdigest()


ROWS = [
    {
        "tender": f"T{i}",
        "subsector": "tjeter",
        "score": 10.0 * i,
        "raw_score": 0.1 * i,
        "rule_component": 0.1,
        "anomaly_component": 0.2,
        "flags": ["single_bidder"],
    }
    for i in range(5)
]


@pytest.fixture
def frozen(tmp_path):
    path, digest = _export(tmp_path, "frozen.json", ROWS)
    freeze = tmp_path / "freeze.json"
    freeze.write_text(json.dumps({"scores_sha256": digest, "model_version": "risk-2.0-x"}))
    return path, freeze


def test_same_outputs_at_another_time_reproduce(tmp_path, frozen):
    new, _ = _export(tmp_path, "new.json", ROWS, generated="2026-12-08 11:00")
    assert reproduce.main([str(new), str(frozen[0]), str(frozen[1])]) == 0


def test_any_changed_field_is_reported(tmp_path, frozen):
    rows = [dict(r) for r in ROWS]
    rows[3]["score"] = 31.0
    new, _ = _export(tmp_path, "new.json", rows)
    assert reproduce.main([str(new), str(frozen[0]), str(frozen[1])]) == 1
    problems = reproduce.differences(json.loads(new.read_text()), json.loads(frozen[0].read_text()))
    assert problems == ["T3: score 31.0 != 30.0"]


def test_refuses_a_frozen_export_that_does_not_match_its_freeze(tmp_path, frozen):
    frozen[0].write_text(frozen[0].read_text().replace("tjeter", "laboratori"))
    new, _ = _export(tmp_path, "new.json", ROWS)
    with pytest.raises(SystemExit, match="not the frozen export"):
        reproduce.main([str(new), str(frozen[0]), str(frozen[1])])

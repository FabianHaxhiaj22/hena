"""The blind-evaluation protocol, tested with fake files (never the real answer key)."""

import hashlib
import json

import pytest

from benchmark import evaluate


def _write(path, obj) -> bytes:
    raw = json.dumps(obj).encode()
    path.write_bytes(raw)
    return raw


@pytest.fixture
def frozen(tmp_path, monkeypatch):
    scores = {
        "model_version": "m-1",
        "config": {},
        "scores": [
            {
                "tender": f"T{i}",
                "subsector": "tjeter",
                "score": float(100 - i),
                "raw_score": 1 - i / 10,
                "rule_component": 0.0,
                "anomaly_component": 0.0,
                "flags": [],
            }
            for i in range(10)
        ],
    }
    raw = _write(tmp_path / "scores.json", scores)
    freeze = tmp_path / "freeze.json"
    _write(
        freeze,
        {
            "model_version": "m-1",
            "scores_sha256": hashlib.sha256(raw).hexdigest(),
            "model_code_commit": "0" * 40,
            "frozen_at": "x",
        },
    )
    monkeypatch.setattr(evaluate, "FREEZE", freeze)
    return tmp_path, scores


def test_refuses_without_freeze(tmp_path, monkeypatch):
    monkeypatch.setattr(evaluate, "FREEZE", tmp_path / "missing.json")
    _write(tmp_path / "scores.json", {"model_version": "m", "scores": []})
    with pytest.raises(SystemExit, match="freeze the model"):
        evaluate.verify_freeze(tmp_path / "scores.json")


def test_refuses_changed_scores(frozen):
    path, scores = frozen
    scores["scores"][0]["score"] = 0.0
    _write(path / "scores.json", scores)
    with pytest.raises(SystemExit, match="does not match the freeze"):
        evaluate.verify_freeze(path / "scores.json")


def test_metrics_on_a_toy_key(frozen):
    path, _ = frozen
    data = evaluate.verify_freeze(path / "scores.json")
    key = {
        "anomalies": [{"type": "a", "tenders": ["T0", "T1"]}, {"type": "b", "tenders": ["T9"]}],
        "subsector_truth": {f"T{i}": "tjeter" for i in range(10)},
    }
    res = evaluate.evaluate(data["scores"], key)
    s = res["rankings"]["score"]
    assert s["precision_at_k"][3] == pytest.approx(2 / 3)  # T0, T1 in the top 3; T9 last
    assert s["per_type"]["a"]["recall_at_planted_k"] == 1.0
    assert s["per_type"]["b"]["recall_at_planted_k"] == 0.0
    assert s["per_type"]["a"]["auc"] == 1.0 and s["per_type"]["b"]["auc"] == 0.0
    assert res["subsector"]["accuracy"] == 1.0


def test_freeze_is_checked_before_the_key_is_read(frozen, tmp_path, monkeypatch):
    path, scores = frozen
    scores["model_version"] = "tampered"
    _write(path / "scores.json", scores)
    opened = []
    real_read_text = evaluate.Path.read_text

    def spy(self, *a, **k):
        opened.append(self)
        return real_read_text(self, *a, **k)

    monkeypatch.setattr(evaluate.Path, "read_text", spy)
    monkeypatch.setattr(
        "sys.argv",
        ["e", "--scores", str(path / "scores.json"), "--answer-key", str(tmp_path / "key.json")],
    )
    with pytest.raises(SystemExit):
        evaluate.main()
    assert not any(p.name == "key.json" for p in opened)

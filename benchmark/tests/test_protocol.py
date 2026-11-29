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


def test_rule_types_stay_outside_the_headline(frozen):
    path, _ = frozen
    data = evaluate.verify_freeze(path / "scores.json")
    key = {
        "anomalies": [
            {"type": "a", "tenders": ["T0"]},
            {"type": "fake_competition", "tenders": ["T1", "T2"]},
        ],
        "subsector_truth": {f"T{i}": "tjeter" for i in range(10)},
    }
    owners = {"C1": ["P-0001"], "C2": ["P-0001"], "C3": ["P-0002"]}
    dataset = {
        "companies": [{"key": k, "owners": v} for k, v in owners.items()],
        "tenders": [
            {"key": "T1", "bids": [{"company": "C1"}, {"company": "C2"}]},
            {"key": "T2", "bids": [{"company": "C2"}, {"company": "C1"}, {"company": "C3"}]},
            {"key": "T3", "bids": [{"company": "C1"}, {"company": "C3"}]},
        ],
    }
    assert evaluate.shared_owner_tenders(dataset) == {"T1", "T2"}
    res = evaluate.evaluate(data["scores"], key, ("fake_competition",), dataset)
    # Headline: 8 tenders, only T0 planted; T1/T2 are neither positive nor negative.
    assert res["n_tenders"] == 8 and res["n_planted"] == 1 and res["n_excluded"] == 2
    assert set(res["rankings"]["score"]["per_type"]) == {"a"}
    rule = res["by_rule"]["fake_competition"]
    assert rule["tenders"] == 2 and rule["rule_recall"] == 1.0 and rule["rule_precision"] == 1.0
    assert "Detectable by rule, by construction" in evaluate.report_md(res, data["manifest"])


def test_explicit_freeze_file_and_dataset_check(frozen, tmp_path, monkeypatch):
    path, _ = frozen
    other = tmp_path / "freeze_other.json"
    manifest = json.loads((tmp_path / "freeze.json").read_text())
    manifest["dataset_seed_fingerprint"] = "abc"
    _write(other, manifest)
    monkeypatch.setattr(evaluate, "FREEZE", tmp_path / "missing.json")
    assert evaluate.verify_freeze(path / "scores.json", other)["manifest"] == manifest
    _write(tmp_path / "key.json", {"seed_fingerprint": "zzz", "anomalies": []})
    monkeypatch.setattr(
        "sys.argv",
        [
            "e",
            "--scores",
            str(path / "scores.json"),
            "--freeze",
            str(other),
            "--answer-key",
            str(tmp_path / "key.json"),
        ],
    )
    with pytest.raises(SystemExit, match="another dataset"):
        evaluate.main()


def test_replication_freeze_requires_the_same_model(frozen, tmp_path):
    from benchmark import freeze

    path, scores = frozen
    ref = tmp_path / "ref.json"
    _write(ref, {"model_version": "m-0", "config": {}})
    with pytest.raises(SystemExit, match="not a replication"):
        freeze.main(
            [
                str(path / "scores.json"),
                "--out",
                str(tmp_path / "f.json"),
                "--expect-model",
                str(ref),
            ]
        )

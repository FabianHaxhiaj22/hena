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


def _frozen_model(tmp_path, name, version, order, flags=None, fingerprint="fp1"):
    """A fake frozen model: ``order`` lists tender numbers from highest to lowest score."""
    rows = [
        {
            "tender": f"T{t}",
            "subsector": "tjeter",
            "score": float(100 - rank),
            "raw_score": 1 - rank / 100,
            "rule_component": 1 - rank / 100,
            "anomaly_component": rank / 100,
            "flags": (flags or {}).get(t, []),
        }
        for rank, t in enumerate(order)
    ]
    raw = _write(tmp_path / f"{name}.json", {"model_version": version, "scores": rows})
    _write(
        tmp_path / f"freeze_{name}.json",
        {
            "model_version": version,
            "scores_sha256": hashlib.sha256(raw).hexdigest(),
            "model_code_commit": "1" * 40,
            "frozen_at": "x",
            "dataset_seed_fingerprint": fingerprint,
        },
    )
    return name, tmp_path / f"{name}.json", tmp_path / f"freeze_{name}.json"


def test_compare_two_frozen_models_side_by_side(tmp_path, monkeypatch):
    m1 = _frozen_model(tmp_path, "v1", "risk-1.0-x", list(range(10)))
    m2 = _frozen_model(
        tmp_path,
        "v2",
        "risk-2.0-y",
        [9, 1, 2, 3, 4, 5, 6, 7, 8, 0],
        flags={9: ["repeat_winner"], 2: ["shared_owner_cobid"]},
    )
    key = {
        "seed_fingerprint": "fp1",
        "anomalies": [
            {"type": "repeat_winner", "tenders": ["T9"]},
            {"type": "fake_competition", "tenders": ["T2"]},
        ],
        "subsector_truth": {f"T{i}": "tjeter" for i in range(10)},
    }
    _write(tmp_path / "key.json", key)
    dataset = {
        "companies": [{"key": "C1", "owners": ["P-1"]}, {"key": "C2", "owners": ["P-1"]}],
        "tenders": [{"key": "T2", "bids": [{"company": "C1"}, {"company": "C2"}]}],
    }
    _write(tmp_path / "dataset.json", dataset)
    report = tmp_path / "report.md"
    monkeypatch.setattr(
        "sys.argv",
        [
            "e",
            "--model",
            *map(str, m1),
            "--model",
            *map(str, m2),
            "--answer-key",
            str(tmp_path / "key.json"),
            "--rule-type",
            "fake_competition",
            "--dataset",
            str(tmp_path / "dataset.json"),
            "--report",
            str(report),
            "--title",
            "Compare",
        ],
    )
    evaluate.main()
    text = report.read_text(encoding="utf-8")
    assert text.startswith("# Compare") and "| Metric | v1 | v2 |" in text
    # T9 is last for v1 and first for v2: per-type AUC 0.00 vs 1.00.
    line = next(x for x in text.splitlines() if x.startswith("| repeat_winner | 1 |"))
    assert "0.00 | 1.00" in line
    # v2's matching indicator fired; v1 has none for fake competition.
    assert "100.0% (repeat_winner)" in text
    fake = [x for x in text.splitlines() if x.startswith("| fake_competition |")]
    assert len(fake) == 2 and "no indicator" in fake[0] and "shared_owner_cobid" in fake[1]
    # Fake competition stays outside the headline: 9 tenders, 1 planted.
    assert "9 synthetic tenders in the headline" in text


def test_compare_refuses_models_frozen_on_other_datasets(tmp_path, monkeypatch):
    m1 = _frozen_model(tmp_path, "v1", "risk-1.0-x", list(range(10)))
    m2 = _frozen_model(tmp_path, "v2", "risk-2.0-y", list(range(10)), fingerprint="fp2")
    with pytest.raises(SystemExit, match="same dataset"):
        evaluate.verify_models([m1, m2])
    m3 = _frozen_model(tmp_path, "v3", "risk-2.0-z", list(range(9)))
    with pytest.raises(SystemExit, match="same tenders"):
        evaluate.verify_models([m1, m3])


def test_compare_checks_every_freeze_before_the_key_is_read(tmp_path, monkeypatch):
    m1 = _frozen_model(tmp_path, "v1", "risk-1.0-x", list(range(10)))
    m2 = _frozen_model(tmp_path, "v2", "risk-2.0-y", list(range(10)))
    (tmp_path / "v2.json").write_text("{}")  # changed after the freeze
    opened = []
    real_read_text = evaluate.Path.read_text

    def spy(self, *a, **k):
        opened.append(self)
        return real_read_text(self, *a, **k)

    monkeypatch.setattr(evaluate.Path, "read_text", spy)
    monkeypatch.setattr(
        "sys.argv",
        [
            "e",
            "--model",
            *map(str, m1),
            "--model",
            *map(str, m2),
            "--answer-key",
            str(tmp_path / "key.json"),
        ],
    )
    with pytest.raises(SystemExit, match="does not match the freeze"):
        evaluate.main()
    assert not any(p.name == "key.json" for p in opened)


def test_v2_uses_its_own_matching_indicators():
    assert evaluate.matching_flags("risk-1.0-abc") is evaluate.MATCHING_FLAGS
    v2 = evaluate.matching_flags("risk-2.0-abc")
    assert v2["bid_rotation"] == ["bid_rotation"]
    assert v2["upheld_appeal_same_winner"] == ["upheld_appeal_same_winner"]
    assert v2["fake_competition"] == ["shared_owner_cobid"]


def test_v3_uses_the_same_indicator_codes_as_v2():
    assert evaluate.matching_flags("risk-3.0-abc") is evaluate.MATCHING_FLAGS_V2

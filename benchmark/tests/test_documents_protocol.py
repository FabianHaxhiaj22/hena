"""Document evaluation: freeze first, refuse changed exports, score correctly."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from synthetic import documents as D  # noqa: E402
from synthetic.generate import generate  # noqa: E402

from benchmark import evaluate_documents as E  # noqa: E402

SEED = "documents-protocol-public-seed"


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    d = tmp_path_factory.mktemp("docs")
    dataset, _ = generate(SEED, scale=0.02)
    docs, truth = D.generate_documents(dataset, SEED, n=40)
    (d / "docs.json").write_text(json.dumps(docs, ensure_ascii=False), encoding="utf-8")
    (d / "truth.json").write_text(json.dumps(truth, ensure_ascii=False), encoding="utf-8")
    perfect = [
        {
            "document": k,
            "mode": "rules",
            "item": v["item"],
            "quantity": v["quantity"],
            "unit": v["unit"],
            "unit_price": 100.0,
            "tailored": v["tailored"],
            "brands": v["brands"],
            "tailored_texts": v["tailored_lines"],
            "fallback": None,
        }
        for k, v in truth["documents"].items()
    ]
    body = {"model_versions": ["test"], "summary": {"modes": {"rules": 40}}, "analyses": perfect}
    (d / "perfect.json").write_text(json.dumps(body), encoding="utf-8")
    return d


def _freeze(files, monkeypatch):
    out = files / "freeze.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "e",
            "freeze",
            "--documents",
            str(files / "docs.json"),
            "--run",
            f"rules={files / 'perfect.json'}",
            "--out",
            str(out),
        ],
    )
    E.main()
    return out


def _evaluate(files, freeze, monkeypatch, truth="truth.json"):
    report = files / "report.md"
    argv = ["e", "evaluate", "--freeze", str(freeze), "--truth", str(files / truth)]
    monkeypatch.setattr(sys, "argv", [*argv, "--report", str(report)])
    E.main()
    return report.read_text(encoding="utf-8")


def test_perfect_export_scores_100(files, monkeypatch):
    freeze = _freeze(files, monkeypatch)
    md = _evaluate(files, freeze, monkeypatch)
    assert "| All | 40 | 100.0% / 100.0% / 100.0% |" in md
    assert "| rules |" in md and "Recall by the phrasing group" in md


def test_changed_export_is_refused(files, monkeypatch):
    freeze = _freeze(files, monkeypatch)
    body = json.loads((files / "perfect.json").read_text(encoding="utf-8"))
    body["analyses"][0]["quantity"] = 1
    (files / "perfect.json").write_text(json.dumps(body), encoding="utf-8")
    with pytest.raises(SystemExit, match="does not match the freeze"):
        _evaluate(files, freeze, monkeypatch)


def test_truth_of_other_documents_is_refused(files, monkeypatch, tmp_path):
    freeze = _freeze(files, monkeypatch)
    other = json.loads((files / "truth.json").read_text(encoding="utf-8"))
    other["seed_fingerprint"] = "000000000000"
    (files / "other.json").write_text(json.dumps(other), encoding="utf-8")
    with pytest.raises(SystemExit, match="other documents"):
        _evaluate(files, freeze, monkeypatch, truth="other.json")


def test_backend_never_reads_document_truth():
    for p in (ROOT / "backend" / "app").rglob("*.py"):
        text = p.read_text(encoding="utf-8")
        assert "documents_truth" not in text and "tailored_lines" not in text, p

"""No real institution, place or company name and no real NIPT appears in the data or UI.

Always checked against synthetic/real_names_blocklist.txt (real municipalities/towns
and real contracting authorities). When the local, gitignored source files exist
(data/raw), real company names and NIPTs are checked too. They never enter the repo.
"""

import csv
import gzip
import json
import re
from pathlib import Path

import pytest

from synthetic.names import load_blocklist, normalize

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
REAL_NIPT = re.compile(r"\b[A-Z]\d{8}[A-Z]\b")
BLOCKED = load_blocklist()
BLOCKED_TOKENS = {b for b in BLOCKED if " " not in b and len(b) >= 4}
BLOCKED_PHRASES = {b for b in BLOCKED if " " in b}


def entity_names(dataset) -> list[str]:
    return [i["name"] for i in dataset["institutions"]] + [c["name"] for c in dataset["companies"]]


def _real(name: str) -> bool:
    n = normalize(name)
    return n in BLOCKED or any(tok in BLOCKED_TOKENS for tok in n.split())


def test_blocklist_is_substantial():
    assert len(BLOCKED) > 1000
    assert "tirane" in BLOCKED and "durres" in BLOCKED


def test_no_real_names_in_data(dataset):
    hits = [n for n in entity_names(dataset) if _real(n)]
    assert hits == []


def test_no_real_nipts_in_data(dataset):
    blob = json.dumps(dataset, ensure_ascii=False)
    assert REAL_NIPT.findall(blob) == []
    assert all(c["nipt"].startswith("SIN") for c in dataset["companies"])


def test_no_real_place_in_titles(dataset):
    for t in dataset["tenders"]:
        assert not any(tok in BLOCKED_TOKENS for tok in normalize(t["title"]).split()), t["title"]


def test_names_are_unique(dataset):
    names = [normalize(n) for n in entity_names(dataset)]
    assert len(names) == len(set(names))


# Data publishers named in the Methodology attribution (required by their licenses).
# They are sources, not entities in the data; allowed on that page only.
ATTRIBUTION_ONLY = {"komisioni i prokurimit publik", "agjencia e prokurimit publik"}


def test_no_real_names_in_ui():
    src = ROOT / "frontend" / "src"
    parts = []
    for p in src.rglob("*"):
        if p.suffix in {".ts", ".tsx", ".css", ".html"}:
            text = normalize(p.read_text(encoding="utf-8"))
            if p.name == "MethodologyPage.tsx":
                for name in ATTRIBUTION_ONLY:
                    text = text.replace(name, " ")
            parts.append(text)
    text = " ".join(parts)
    text += " " + normalize((ROOT / "frontend" / "index.html").read_text(encoding="utf-8"))
    words = set(text.split())
    assert [p for p in BLOCKED_PHRASES if f" {p} " in f" {text} "] == []
    assert sorted(t for t in BLOCKED_TOKENS if t in words) == []


APP_DATASET = ROOT / "data" / "synthetic" / "dataset.json"


@pytest.mark.skipif(not APP_DATASET.exists(), reason="no generated app dataset on this machine")
def test_app_dataset_has_no_real_names():
    """The dataset actually loaded into the app (generated with the secret seed)."""
    app = json.loads(APP_DATASET.read_text(encoding="utf-8"))
    assert [n for n in entity_names(app) if _real(n)] == []
    assert REAL_NIPT.findall(json.dumps(app, ensure_ascii=False)) == []
    if (RAW / "mendeley_nfhtfwn5nk").exists():
        test_no_real_company_names_or_nipts_from_local_sources(app)


@pytest.mark.skipif(not (RAW / "mendeley_nfhtfwn5nk").exists(), reason="local raw data not present")
def test_no_real_company_names_or_nipts_from_local_sources(dataset):
    """Compared against real winners in the local (gitignored) Mendeley file."""
    csv.field_size_limit(10**8)
    real_names, real_nipts = set(), set()
    path = RAW / "mendeley_nfhtfwn5nk" / "AL_pp_sanctions_data.csv.gz"
    with gzip.open(path, "rt", encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            real_names.add(normalize(r["bidder_name"]))
            real_nipts.update(r["bidder_id"].split())
    kpp = RAW / "kpp_ocds" / "full.jsonl.gz"
    if kpp.exists():
        with gzip.open(kpp, "rt", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    author = (json.loads(line).get("complaints") or {}).get("author") or {}
                    real_names.add(normalize(author.get("name") or ""))
    real_names.discard("")
    ours = {normalize(n) for n in entity_names(dataset)}
    assert ours & real_names == set()
    assert {c["nipt"] for c in dataset["companies"]} & real_nipts == set()
    # No synthetic brand (the distinctive first word) equals a real company's full name.
    brands = {normalize(n).split()[0] for n in entity_names(dataset)}
    assert brands & real_names == set()

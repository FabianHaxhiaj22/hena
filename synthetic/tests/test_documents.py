"""Synthetic tender documents: consistent with the dataset, fictional, truth kept apart."""

import json
import re
import sys

import pytest

from synthetic import documents as D
from synthetic.names import load_blocklist, normalize
from synthetic.titles import ORIGINAL, TEMPLATES

BLOCKED_TOKENS = {b for b in load_blocklist() if " " not in b and len(b) >= 4}
PUBLIC_SEED = "documents-tests-not-the-real-seed"
TITLE_SUBSECTOR = {t: s for s, ts in TEMPLATES.items() for t in ts}


@pytest.fixture(scope="module")
def docgen(dataset):
    return D.generate_documents(dataset, PUBLIC_SEED, n=200)


def test_documents_belong_to_supply_tenders(docgen, dataset):
    docs, truth = docgen
    tenders = {t["key"]: t for t in dataset["tenders"]}
    assert len(docs["documents"]) == 200
    for d in docs["documents"]:
        t = tenders[d["tender"]]
        assert t["contract_type"] == "Mallra"
        assert t["reference"] in d["text"] and t["title"] in d["text"]
        assert truth["documents"][d["key"]]["tender"] == d["tender"]


def test_documents_carry_no_truth(docgen):
    docs, truth = docgen
    blob = json.dumps(docs, ensure_ascii=False)
    assert "tailored" not in blob and "unit_price_ref" not in blob
    assert set(docs) == {"meta", "documents"}
    assert set(docs["documents"][0]) == {"key", "tender", "kind", "text"}
    assert "documents" in truth and truth["seed_fingerprint"] == docs["meta"]["seed_fingerprint"]


def test_quantity_matches_the_ceiling(docgen, dataset):
    docs, truth = docgen
    tenders = {t["key"]: t for t in dataset["tenders"]}
    for v in truth["documents"].values():
        t = tenders[v["tender"]]
        implied = t["ceiling"] / v["quantity"]
        # Rounding the quantity to two significant digits moves the price by < ~10%.
        lo, hi = next((x[2], x[3]) for s in D.CATALOG.values() for x in s if x[0] == v["item"])
        assert 0.85 * lo <= implied <= 1.15 * hi or v["quantity"] <= 10


def test_tailored_share_and_lines(docgen):
    _, truth = docgen
    vals = list(truth["documents"].values())
    share = sum(v["tailored"] for v in vals) / len(vals)
    assert 0.15 < share < 0.35
    docs = {d["key"]: d["text"] for d in docgen[0]["documents"]}
    for k, v in truth["documents"].items():
        for line in v["tailored_lines"]:
            assert line in docs[k]
        if not v["tailored"]:
            assert not v["tailored_lines"] and not v["brands"]


def test_reference_brands_or_equivalent_are_hard_negatives(docgen):
    _, truth = docgen
    clean = [v for v in truth["documents"].values() if not v["tailored"]]
    assert any("n_equivalent" in v["neutral_phrasings"] for v in clean)


def test_quantity_appears_in_the_text(docgen):
    docs, truth = docgen
    texts = {d["key"]: d["text"] for d in docs["documents"]}
    for k, v in truth["documents"].items():
        q = v["quantity"]
        forms = {str(q), f"{q:,}".replace(",", "."), f"{q:,}".replace(",", " ")}
        assert any(f in texts[k] for f in forms), (k, q)


def test_no_real_names_or_brands(docgen):
    docs, _ = docgen
    for d in docs["documents"]:
        words = set(normalize(d["text"]).split())
        assert not words & BLOCKED_TOKENS, d["key"]
        assert not words & D.REAL_BRANDS, d["key"]


def test_number_formats_vary():
    import random

    rng = random.Random(1)
    styles = {D.format_number(12500, rng)[1] for _ in range(50)}
    assert styles == {"dot", "space", "plain"}
    assert D.format_number(950, rng) == ("950", "plain")
    assert D.nice_round(12345) == 12000 and D.nice_round(7.4) == 7


def test_deterministic(dataset):
    a = D.generate_documents(dataset, PUBLIC_SEED, n=20)
    b = D.generate_documents(dataset, PUBLIC_SEED, n=20)
    assert a[0]["documents"] == b[0]["documents"] and a[1]["documents"] == b[1]["documents"]
    c = D.generate_documents(dataset, PUBLIC_SEED + "-other", n=20)
    assert c[0]["documents"] != a[0]["documents"]


def test_cli_requires_secret_seed_and_separate_truth(tmp_path, monkeypatch, dataset):
    path = tmp_path / "dataset.json"
    path.write_text(json.dumps(dataset, ensure_ascii=False), encoding="utf-8")
    monkeypatch.delenv("HENA_DOCS_SEED", raising=False)
    monkeypatch.setattr(sys, "argv", ["d", "--dataset", str(path)])
    with pytest.raises(SystemExit, match="HENA_DOCS_SEED"):
        D.main()
    monkeypatch.setenv("HENA_DOCS_SEED", "x")
    argv = ["d", "--dataset", str(path), "--out", str(tmp_path / "a.json")]
    monkeypatch.setattr(sys, "argv", [*argv, "--truth", str(tmp_path / "b.json")])
    with pytest.raises(SystemExit, match="must not live next to"):
        D.main()


def test_refuses_an_answer_key_as_dataset(tmp_path, monkeypatch, answer_key):
    path = tmp_path / "key.json"
    path.write_text(json.dumps(answer_key), encoding="utf-8")
    monkeypatch.setenv("HENA_DOCS_SEED", "x")
    out, truth = tmp_path / "s" / "d.json", tmp_path / "b" / "t.json"
    argv = ["d", "--dataset", str(path), "--out", str(out), "--truth", str(truth)]
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit, match="answer key"):
        D.main()


def test_units_cover_the_catalog():
    for items in D.CATALOG.values():
        for _, unit, lo, hi, specs in items:
            assert unit in D.UNIT_FORMS and 0 < lo < hi and specs
    assert re.fullmatch(r"[A-Z]{2}-\d{3}", D.make_model(__import__("random").Random(0), "Zorvex"))


def test_held_out_phrasings_are_used_and_recorded(dataset):
    docs, truth = D.generate_documents(dataset, PUBLIC_SEED, n=300)
    held = {p for p, _ in D.QUANTITY_HELD_OUT}
    dev = {p for p, _ in D.QUANTITY_DEV}
    used = {v["quantity_phrasing"] for v in truth["documents"].values()}
    assert used & held and used & dev
    assert truth["phrasing_groups"] == ["dev", "held_out"]
    tailored_ids = {i for v in truth["documents"].values() for i in v["tailored_phrasings"]}
    assert tailored_ids & {p for p, _ in D.TAILORED_HELD_OUT}
    only_dev = D.generate_documents(dataset, PUBLIC_SEED, n=50, groups=("dev",))[1]
    assert {v["quantity_phrasing"] for v in only_dev["documents"].values()} <= dev


def test_each_document_is_about_what_its_title_buys(docgen, dataset):
    """ "Blerje karburanti" buys fuel: its document must not be about detergent."""
    docs, truth = docgen
    tenders = {t["key"]: t for t in dataset["tenders"]}
    by_name = {x[0]: s for s, items in D.CATALOG.items() for x in items}
    for d in docs["documents"]:
        title = tenders[d["tender"]]["title"]
        item = truth["documents"][d["key"]]["item"]
        assert item in [x[0] for x in D.items_for_title(title)], (title, item)
        assert f"Artikulli: {item}." in d["text"]
        base = re.sub(r" për vitin \d{4}$", "", title)
        assert by_name[item] == TITLE_SUBSECTOR[base], (title, item)


def test_title_map_covers_every_goods_title_and_no_service():
    for title, names in D.TITLE_ITEMS.items():
        assert title in TITLE_SUBSECTOR, title
        catalog = {x[0] for x in D.CATALOG[TITLE_SUBSECTOR[title]]}
        assert names and set(names) <= catalog, title
    services = ("Mirëmbajtje", "Shërbim", "Riparim")
    for titles in ORIGINAL.values():  # the templates the v1–v3 datasets use
        for title in titles:
            if title.startswith(services):
                assert title not in D.TITLE_ITEMS, title
            else:
                assert title in D.TITLE_ITEMS, f"goods title without items: {title}"
    assert not D.items_for_title("Shërbimi i pastrimit për vitin 2020")
    assert [x[0] for x in D.items_for_title("Blerje karburanti për vitin 2014")] == [
        "Naftë për ngrohje dhe gjenerator"
    ]

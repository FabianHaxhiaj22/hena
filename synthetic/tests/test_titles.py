"""Title variation step, held-out templates and the labelled title corpus."""

import random
from collections import Counter

import pytest

from synthetic import generate as g
from synthetic import titles as T
from synthetic.names import load_blocklist, normalize

BLOCKED_TOKENS = {b for b in load_blocklist() if " " not in b and len(b) >= 4}


@pytest.fixture(scope="module")
def corpus():
    return T.build_corpus(per_template=20)


def test_original_templates_are_the_generators():
    # titles.py copies the v1–v3 templates so generate.py stays unchanged; keep them in sync.
    assert g.TITLES == T.ORIGINAL
    assert g.GENERIC_TITLES == T.GENERIC
    assert set(T.TEMPLATES) == set(g.SUBSECTORS)


def test_every_subsector_has_new_templates():
    for s in T.SUBSECTORS:
        assert len(T.EXTRA[s]) >= 6
        assert not set(T.EXTRA[s]) & set(T.ORIGINAL[s])


def test_variation_is_deterministic_and_actually_varies():
    a = [T.vary(t, random.Random(7), 2020) for t in T.TEMPLATES["laboratori"]]
    b = [T.vary(t, random.Random(7), 2020) for t in T.TEMPLATES["laboratori"]]
    assert a == b
    rng = random.Random(3)
    variants = {T.vary("Blerje reagentësh për laboratorin biokimik", rng) for _ in range(200)}
    assert len(variants) > 50


def test_variation_steps():
    rng = random.Random(0)
    assert T._strip_diacritics("Blerje çantash për pacientët") == "Blerje cantash per pacientet"
    assert T._reorder("Blerje provëzash dhe materialesh laboratorike", random.Random(1)) in {
        "Blerje materialesh laboratorike dhe provëzash",
    }
    typo = T._typo("Blerje antibiotikësh", rng)
    assert typo != "Blerje antibiotikësh" and abs(len(typo) - len("Blerje antibiotikësh")) <= 1
    syn = T._replace_words("Blerje barnash", T.SYNONYMS, random.Random(5), 1.0)
    assert syn.split()[0][0].isupper() and syn != "Blerje barnash"


def test_held_out_templates_are_disjoint_and_stable():
    split = T.split_templates()
    assert split == T.split_templates()
    for s, parts in split.items():
        assert not set(parts["test"]) & set(parts["train"])
        assert sorted(parts["test"] + parts["train"]) == list(range(len(T.TEMPLATES[s])))
        assert len(parts["test"]) >= 2 and len(parts["train"]) >= 4


def test_corpus_test_templates_never_appear_in_training(corpus):
    recs = [r for r in corpus["records"] if not r["generic"]]
    train = {r["template"] for r in recs if r["split"] == "train"}
    test = {r["template"] for r in recs if r["split"] == "test"}
    assert train and test and not train & test
    held = {t for ts in corpus["meta"]["held_out_templates"].values() for t in ts}
    assert held == test
    seen = {r["template"] for r in recs if r["split"] == "seen"}
    assert seen == train  # fresh variations of training templates only


def test_seen_split_does_not_change_train_and_test():
    a = T.build_corpus(per_template=5, per_template_seen=0)["records"]
    b = [r for r in T.build_corpus(per_template=5)["records"] if r["split"] != "seen"]
    assert a == b


def test_corpus_labels_and_shares(corpus):
    recs = corpus["records"]
    assert Counter(r["subsector"] for r in recs).keys() == set(T.SUBSECTORS)
    generic = [r for r in recs if r["generic"]]
    medical = [r for r in recs if r["subsector"] != "tjeter"]
    assert 0.05 < len(generic) / len(medical) < 0.11
    assert all(r["subsector"] != "tjeter" for r in generic)
    # The clean text is the template; the title is a varied rendering of it.
    for r in recs[:200]:
        assert r["clean"] in (T.TEMPLATES[r["subsector"]] + T.GENERIC)
    assert sum(r["title"] != r["clean"] for r in recs) / len(recs) > 0.7


def test_corpus_has_no_real_place_names(corpus):
    for r in corpus["records"]:
        assert not any(tok in BLOCKED_TOKENS for tok in normalize(r["title"]).split()), r


def test_generator_title_variation_changes_only_titles():
    plain, key_plain = g.generate("titles-test-seed", scale=0.02)
    varied, key_varied = g.generate("titles-test-seed", scale=0.02, title_variation=True)
    assert key_plain == key_varied
    for a, b in zip(plain["tenders"], varied["tenders"], strict=True):
        assert {k: v for k, v in a.items() if k != "title"} == {
            k: v for k, v in b.items() if k != "title"
        }
    changed = sum(
        a["title"] != b["title"] for a, b in zip(plain["tenders"], varied["tenders"], strict=True)
    )
    assert changed / len(plain["tenders"]) > 0.9
    assert varied["meta"]["title_variation"] is True
    assert "title_variation" not in plain["meta"]


def test_generator_variation_keeps_split_purchase_titles_shared():
    ds, key = g.generate("titles-test-seed", scale=0.02, title_variation=True)
    by_key = {t["key"]: t for t in ds["tenders"]}
    for a in key["anomalies"]:
        if a["type"] == "split_purchase":
            assert len({by_key[k]["title"] for k in a["tenders"]}) == 1


def test_generator_varied_titles_have_no_real_place_names():
    ds, _ = g.generate("titles-test-seed", scale=0.02, title_variation=True)
    for t in ds["tenders"]:
        assert not any(tok in BLOCKED_TOKENS for tok in normalize(t["title"]).split()), t["title"]

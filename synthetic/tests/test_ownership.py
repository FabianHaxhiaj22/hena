"""Synthetic ownership: anonymous owner codes, holding groups, the fake-competition anomaly.

Runs on the public test seed (conftest.TEST_SEED), never on the secret one.
"""

import re
from collections import Counter, defaultdict
from itertools import combinations

from synthetic.generate import MAX_OWNERS, generate
from synthetic.tests.conftest import TEST_SEED

CODE = re.compile(r"^P-\d{4}$")


def _siblings(dataset: dict) -> set[frozenset[str]]:
    by_owner = defaultdict(set)
    for c in dataset["companies"]:
        for o in c["owners"]:
            by_owner[o].add(c["key"])
    return {frozenset(p) for cs in by_owner.values() for p in combinations(sorted(cs), 2)}


def _shared_owner_cobid_tenders(dataset: dict) -> set[str]:
    sib = _siblings(dataset)
    out = set()
    for t in dataset["tenders"]:
        keys = sorted({b["company"] for b in t["bids"]})
        if any(frozenset(p) in sib for p in combinations(keys, 2)):
            out.add(t["key"])
    return out


def test_owners_are_anonymous_codes_only(dataset):
    codes = [o for c in dataset["companies"] for o in c["owners"]]
    assert codes and all(CODE.match(o) for o in codes)
    # No other owner fields (no names) anywhere on a company.
    fields = {"key", "name", "nipt", "subsectors", "owners"}
    assert all(set(c) == fields for c in dataset["companies"])


def test_most_companies_have_one_or_two_owners(dataset):
    n = Counter(len(c["owners"]) for c in dataset["companies"])
    assert min(n) >= 1 and max(n) <= MAX_OWNERS
    assert (n[1] + n[2]) / sum(n.values()) >= 0.8
    assert all(len(set(c["owners"])) == len(c["owners"]) for c in dataset["companies"])


def test_some_ownership_is_shared(dataset):
    by_owner = Counter(o for c in dataset["companies"] for o in c["owners"])
    shared = {o for o, k in by_owner.items() if k >= 2}
    in_groups = {c["key"] for c in dataset["companies"] if set(c["owners"]) & shared}
    assert 0.05 <= len(in_groups) / len(dataset["companies"]) <= 0.25


def test_shared_owner_bidding_happens_only_in_planted_tenders(dataset, answer_key):
    planted = [a for a in answer_key["anomalies"] if a["type"] == "fake_competition"]
    assert len(planted) >= 3
    planted_tenders = {k for a in planted for k in a["tenders"]}
    assert _shared_owner_cobid_tenders(dataset) == planted_tenders
    tenders = {t["key"]: t for t in dataset["tenders"]}
    sib = _siblings(dataset)
    for a in planted:
        winner, sister = a["companies"]
        assert frozenset((winner, sister)) in sib
        for k in a["tenders"]:
            t = tenders[k]
            assert t["winner"] == winner
            bids = {b["company"]: b for b in t["bids"]}
            assert not bids[sister]["is_winner"]
            assert 1.0 < bids[sister]["value"] / t["winning_bid"] <= 1.11
            assert t["num_bidders"] == len(t["bids"])
            assert [b["rank"] for b in t["bids"]] == list(range(1, len(t["bids"]) + 1))


def test_fake_competition_does_not_touch_other_planted_tenders(answer_key):
    seen: dict[str, str] = {}
    for a in answer_key["anomalies"]:
        for k in a["tenders"]:
            assert k not in seen or seen[k] == a["type"] == "fake_competition", k
            seen[k] = a["type"]
    fake = {k for k, typ in seen.items() if typ == "fake_competition"}
    assert fake and all(seen[k] == "fake_competition" for k in fake)


def test_without_ownership_the_v1_generator_is_reproduced():
    v1, k1 = generate(TEST_SEED, scale=0.03, ownership=False)
    v2, k2 = generate(TEST_SEED, scale=0.03, ownership=True)
    assert all("owners" not in c for c in v1["companies"])
    assert not any(a["type"] == "fake_competition" for a in k1["anomalies"])
    # Ownership uses its own random stream: the other anomalies and the tenders are the
    # same, except for the cover bids added to the planted fake-competition tenders.
    others = [a for a in k2["anomalies"] if a["type"] != "fake_competition"]
    assert others == k1["anomalies"]
    fake = {k for a in k2["anomalies"] if a["type"] == "fake_competition" for k in a["tenders"]}
    for t1, t2 in zip(v1["tenders"], v2["tenders"], strict=True):
        if t1["key"] in fake:
            assert len(t2["bids"]) == len(t1["bids"]) + 1
        else:
            assert t1 == t2

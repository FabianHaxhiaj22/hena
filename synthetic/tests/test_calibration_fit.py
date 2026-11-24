"""The synthetic data reproduces the real aggregate statistics (within tolerance)."""

import json
import statistics
from collections import Counter

from synthetic.generate import CALIBRATION, PROCEDURES, generate

CAL = json.loads(CALIBRATION.read_text(encoding="utf-8"))
M = CAL["mendeley"]


def test_calibration_holds_aggregates_only():
    text = CALIBRATION.read_text(encoding="utf-8")
    assert "buyer_name" not in text and "bidder_name" not in text
    assert "10.17632/nfhtfwn5nk.2" in text and "CC BY-NC-SA 4.0" in text
    assert CAL["_min_cell"] >= 10


def test_single_bid_share(dataset):
    t = dataset["tenders"]
    share = sum(x["num_bidders"] == 1 for x in t) / len(t)
    assert abs(share - M["single_bid_share"]) < 0.03


def test_small_value_share(dataset):
    t = dataset["tenders"]
    share = sum(x["procedure_type"] == "small_value" for x in t) / len(t)
    assert abs(share - M["small_value_share"]) < 0.03


def test_procedure_mix(dataset):
    t = dataset["tenders"]
    labels = {label: name for name, (_, label) in PROCEDURES.items()}
    got = Counter(labels[x["procedure_type_raw"]] for x in t)
    for name, cell in M["procedures"].items():
        assert abs(got[name] / len(t) - cell["share"]) < 0.02, name


def test_year_distribution(dataset):
    years = Counter(x["announced_on"][:4] for x in dataset["tenders"])
    real = M["per_year"]
    total_real = sum(real.values())
    for y, c in real.items():
        assert abs(years[y] / len(dataset["tenders"]) - c / total_real) < 0.015, y


def test_value_ranges(dataset):
    small = [x["winning_bid"] for x in dataset["tenders"] if x["procedure_type"] == "small_value"]
    real = M["procedures"]["Small Value"]["winning_bid_all"]
    assert real["p25"] * 0.7 < statistics.median(small) < real["p75"] * 1.3
    assert all(x["winning_bid"] <= x["ceiling"] for x in dataset["tenders"])


def test_appeal_rate(dataset):
    non_small = [x for x in dataset["tenders"] if x["procedure_type"] != "small_value"]
    rate = len(dataset["appeals"]) / len(non_small)
    assert abs(rate - CAL["kpp"]["appeals_per_non_small_value_tender"]) < 0.03


def test_every_subsector_is_present(answer_key):
    subs = Counter(answer_key["subsector_truth"].values())
    assert len(subs) == 9 and min(subs.values()) >= 20


def test_same_seed_same_data():
    a, ka = generate("determinism-check", scale=0.02)
    b, kb = generate("determinism-check", scale=0.02)
    a["meta"].pop("generated_at")
    b["meta"].pop("generated_at")
    assert a == b and ka == kb
    c, _ = generate("another-seed", scale=0.02)
    assert c["tenders"] != a["tenders"]

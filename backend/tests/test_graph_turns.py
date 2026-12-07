"""Graph 1.3: bid rotation as turn-taking of a small group at one buyer (no answer key)."""

import math
from datetime import date, timedelta
from itertools import permutations, product

import pandas as pd
import pytest
from scipy.stats import chi2

from app.graph.config import (
    GRAPH_CODE_VERSION,
    ROTATION_CODE_VERSION,
    RotationThresholds,
    TurnTakingThresholds,
)
from app.graph.rotation import rotation_pairs
from app.graph.turns import (
    changes,
    fisher,
    p_at_least,
    p_turns,
    strength,
    turn_taking_groups,
)

T = TurnTakingThresholds()
A, B, C = 1, 2, 3


def brute_changes(counts: tuple[int, ...]) -> list[int]:
    items = [i for i, n in enumerate(counts) for _ in range(n)]
    return [changes(list(o)) for o in set(permutations(items))]


def no_repeat_orders(counts: tuple[int, ...]) -> int:
    """Orders with no two equal neighbours (inclusion–exclusion over runs, an independent
    formula): Σ_k Π_i (−1)^(n_i − k_i) C(n_i − 1, k_i − 1) × (Σk)! / Π k_i!."""
    total = 0
    for ks in product(*[range(1, n + 1) for n in counts]):
        term = math.factorial(sum(ks)) // math.prod(math.factorial(k) for k in ks)
        for n, k in zip(counts, ks, strict=True):
            term *= (-1) ** (n - k) * math.comb(n - 1, k - 1)
        total += term
    return total


class Cell:
    """A buyer (1) × market (laboratori) built tender by tender, one per date."""

    def __init__(self):
        self.tenders: list[dict] = []
        self.bids: list[dict] = []
        self.day = 0

    def add(self, winner: int, bidders=(), same_day: bool = False) -> int:
        if not same_day:
            self.day += 7
        tid = len(self.tenders) + 1
        self.tenders.append(
            {
                "tender_id": tid,
                "institution_id": 1,
                "subsector": "laboratori",
                "winner_id": winner,
                "announced_on": date(2020, 1, 1) + timedelta(days=self.day),
            }
        )
        for c in {winner, *bidders}:
            self.bids.append({"tender_id": tid, "company_id": c})
        return tid

    def frames(self):
        return pd.DataFrame(self.tenders), pd.DataFrame(self.bids)

    def groups(self, t: TurnTakingThresholds = T) -> pd.DataFrame:
        return turn_taking_groups(*self.frames(), t)


def outsiders(cell: Cell, n: int, start: int = 100, bidders=()) -> None:
    for k in range(n):
        cell.add(start + k, bidders)


def group(df: pd.DataFrame, *members: int) -> dict:
    hit = df[df["members"].map(lambda m: sorted(m) == sorted(members))]
    assert len(hit) == 1
    return hit.iloc[0].to_dict()


# ------------------------------------------------------------------ versions


def test_graph_versions():
    # graph 1.2 stays the version of the stored graph runs and of risk model v2
    assert GRAPH_CODE_VERSION == "graph-1.2"
    assert ROTATION_CODE_VERSION == "graph-1.3"


# ----------------------------------------------------------------- formulas


@pytest.mark.parametrize("counts", [(3, 3), (4, 2), (3, 2, 2), (4, 3, 2), (2, 2, 2), (5, 1)])
def test_p_turns_equals_brute_force(counts):
    seen = brute_changes(counts)
    for observed in range(sum(counts)):
        brute = sum(1 for c in seen if c >= observed) / len(seen)
        assert p_turns(counts, observed) == pytest.approx(brute)


@pytest.mark.parametrize("counts", [(4, 4, 4), (5, 4, 3), (6, 6), (3, 3, 3)])
def test_perfect_turns_match_an_independent_formula(counts):
    n = sum(counts)
    orders = math.factorial(n) // math.prod(math.factorial(c) for c in counts)
    assert p_turns(counts, n - 1) == pytest.approx(no_repeat_orders(counts) / orders)


def test_p_turns_known_values():
    # A B A B A B: 2 of the 20 orders of three A and three B alternate perfectly.
    assert p_turns((3, 3), 5) == pytest.approx(2 / 20)
    assert p_turns((4, 4), 7) == pytest.approx(2 / 70)
    assert p_turns((6, 6), 11) == pytest.approx(2 / math.comb(12, 6))
    # Nothing is unusual about at least zero changes; order of the counts does not matter.
    assert p_turns((5, 2, 3), 0) == 1.0
    assert p_turns((5, 2, 3), 6) == pytest.approx(p_turns((2, 3, 5), 6))
    # One company winning 12 times and another 3 can change at most 6 times.
    assert p_turns((12, 3), 7) == 0.0


def test_p_turns_large_counts_use_a_seeded_permutation_test():
    counts = (40, 40, 39)  # too many states for the exact count
    a = p_turns(counts, 80)
    assert a == p_turns(counts, 80)  # deterministic
    assert 0 < a < 1
    assert p_turns(counts, 118) < 1e-3


def test_p_at_least_equals_brute_force():
    probs = [0.1, 0.5, 0.3, 0.8]
    for x in range(len(probs) + 2):
        brute = sum(
            math.prod(p if o else 1 - p for p, o in zip(probs, out, strict=True))
            for out in product([0, 1], repeat=len(probs))
            if sum(out) >= x
        )
        assert p_at_least(probs, x) == pytest.approx(brute)


def test_fisher_is_chi_square_with_four_degrees_of_freedom():
    for p1, p2 in [(0.1, 0.0156), (0.5, 0.5), (0.03, 0.9), (1e-4, 0.2)]:
        stat = -2 * (math.log(p1) + math.log(p2))
        assert fisher(p1, p2) == pytest.approx(chi2.sf(stat, 4))
    assert fisher(1.0, 1.0) == 1.0


def test_strength_is_half_at_the_threshold_and_full_at_a_hundredth():
    assert strength(0.01, 0.01) == pytest.approx(0.5)
    assert strength(0.001, 0.01) == pytest.approx(0.75)
    assert strength(0.0001, 0.01) == pytest.approx(1.0)
    assert strength(1e-9, 0.01) == 1.0
    assert strength(0.011, 0.01) == 0.0


# ---------------------------------------------------------------- the test


def rotation_cell(rounds: int = 4) -> Cell:
    """A, B and C take turns (A B C A B C …); on every turn the other two cover-bid.
    Ten outsiders win tenders in between, without the group bidding."""
    cell = Cell()
    for r in range(rounds):
        for w in (A, B, C):
            cell.add(w, bidders={A, B, C})
        outsiders(cell, 3 if r < 3 else 1, start=100 + 10 * r)
    return cell


def test_a_rotating_group_with_cover_bids_is_flagged():
    df = rotation_cell().groups()
    trio = group(df, A, B, C)
    assert trio["turns"] == [4, 4, 4] and trio["changes"] == 11
    assert trio["alternation"] == 1.0
    assert trio["group_share"] == 1.0  # outsiders only won where the group did not bid
    assert trio["cover_bids"] == 12 and trio["outside_tenders"] == 10
    assert trio["tested"] == 4  # three pairs and the trio pass the structural gates
    assert trio["p_turns"] == pytest.approx(no_repeat_orders((4, 4, 4)) / 34650)
    assert trio["p_cover"] < 1e-6
    assert trio["flagged"] and trio["strength"] == 1.0
    assert len(trio["tender_ids"]) == 12


def test_two_way_cover_bids_are_not_genuine_competition_any_more():
    cell = rotation_cell()
    flagged_13 = cell.groups()["flagged"].any()
    t, b = cell.frames()
    pairs = rotation_pairs(t.assign(value=1.0), b, RotationThresholds())
    # Graph 1.2: A beats B on A's turns and B beats A on B's: "contested", never flagged.
    assert (pairs["contested_bids"] > 0).all() and not pairs["flagged"].any()
    assert flagged_13


def test_cover_bids_alone_do_not_flag_without_turn_taking():
    cell = Cell()
    for w in [A] * 4 + [B] * 4 + [C] * 4:  # blocks, not turns
        cell.add(w, bidders={A, B, C})
    outsiders(cell, 10)
    df = cell.groups()
    trio = group(df, A, B, C)
    assert trio["p_cover"] < 1e-6 and trio["p_turns"] == 1.0
    assert not df["flagged"].any()


def test_turn_taking_alone_can_flag_when_long_enough():
    cell = Cell()
    for w in [A, B] * 6:  # no cover bids, no outsiders
        cell.add(w)
    pair = group(cell.groups(), A, B)
    assert math.isnan(pair["p_cover"])  # nothing to compare cover bids with
    assert pair["p_group"] == pytest.approx(pair["p_turns"])
    assert pair["p_turns"] == pytest.approx(2 / math.comb(12, 6))
    assert pair["flagged"]
    assert pair["strength"] == pytest.approx(0.5 + 0.25 * math.log10(0.01 / pair["p_adjusted"]))

    short = Cell()
    for w in [A, B] * 3:  # A B A B A B is one random order in ten: not enough
        short.add(w)
    assert not short.groups()["flagged"].any()


def test_outsiders_winning_where_the_group_bids_mean_no_control():
    cell = Cell()
    for _ in range(4):
        for w in (A, B, C):
            cell.add(w, bidders={A, B, C})
            outsiders(cell, 1, start=200 + cell.day, bidders={A})  # A bids and loses
            outsiders(cell, 1, start=300 + cell.day, bidders={B})
    df = cell.groups()
    trio = group(df, A, B, C)
    assert trio["group_share"] < T.min_group_share
    assert trio["tested"] == 0 and math.isnan(trio["p_turns"])
    assert not trio["flagged"]


def test_same_day_wins_are_not_turns_but_belong_to_the_group():
    cell = Cell()
    for w in [A, B] * 6:
        cell.add(w)
    x = cell.add(A)
    y = cell.add(B, same_day=True)
    cell.add(A)
    pair = group(cell.groups(), A, B)
    assert pair["turns"] == [7, 6]  # the shared date is left out of the sequence
    assert x in pair["tender_ids"] and y in pair["tender_ids"]


def test_needs_three_turns_each():
    cell = Cell()
    for w in [A, B, A, B, A]:
        cell.add(w)
    assert cell.groups().empty  # B has two wins: no candidate group


def test_more_tested_groups_need_stronger_evidence():
    one = Cell()
    for w in [A, B] * 6:
        one.add(w, bidders={A, B})
    outsiders(one, 6)
    base = group(one.groups(), A, B)

    more = Cell()
    for w in [A, B] * 6:
        more.add(w, bidders={A, B})
    for c in (7, 8, 9):  # three more regular suppliers who share the same tenders
        for _ in range(3):
            more.add(c, bidders={A, B})
    outsiders(more, 6)
    df = more.groups()
    pair = group(df, A, B)
    assert pair["tested"] > base["tested"] == 1
    assert pair["p_adjusted"] == pytest.approx(min(1.0, pair["tested"] * pair["p_group"]))
    assert pair["p_adjusted"] > base["p_adjusted"]


def test_honest_random_order_rarely_passes():
    """A market of three regular suppliers that always all bid and win in random order:
    across 200 independent buyers, almost none is flagged."""
    import random

    rng = random.Random(7)  # noqa: S311 (test data, not security)
    t_all, b_all = [], []
    for buyer in range(200):
        cell = Cell()
        for _ in range(12):
            cell.add(rng.choice([A, B, C]), bidders={A, B, C})
        outsiders(cell, 6, bidders={A, B, C})
        t, b = cell.frames()
        t["institution_id"] = buyer
        t["tender_id"] += 1000 * buyer
        b["tender_id"] += 1000 * buyer
        t_all.append(t)
        b_all.append(b)
    df = turn_taking_groups(pd.concat(t_all), pd.concat(b_all), T)
    assert df["flagged"].sum() <= 2

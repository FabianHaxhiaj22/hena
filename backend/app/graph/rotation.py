"""Possible bid rotation: companies that take turns winning at the same buyer while never
bidding against each other in that market.

The check works per *cell* = one buyer (institution) × one market (subsector). For every
pair of companies A, B that each won at least ``min_wins_each`` tenders in the cell:

1. **Never against each other.** ``co_bids_market`` = tenders of that subsector (at any
   buyer) where both A and B submitted a bid. Must be ≤ ``max_co_bids`` (default 0).
2. **Taking turns.** List the cell's tenders won by A or B in date order, e.g.
   A B A B A. ``alternation`` = share of consecutive wins where the winner changed
   (changes ÷ (wins − 1)). A B A B → 1.0; A A A B B B → 0.2. It is only high when both
   win about equally often: one company winning 19 times and the other 3 is not taking
   turns (at most 6 changes in 21 steps → 0.29).
3. **Not just chance.** If A and B chose their tenders in the cell independently of each
   other, how likely is it that they would never bid on the same one? With n tenders in
   the cell, A bidding on a of them and B on b, that probability is
   C(n − a, b) / C(n, b) (hypergeometric, zero overlap). Two companies that each bid on
   half of a buyer's tenders and never meet are very unlikely to be independent.
   ``p_no_meeting`` must be ≤ ``max_p_no_meeting``.

``score`` = (1 − p_no_meeting) × alternation, in [0, 1], to rank pairs. It is 0 when the
pair did bid against each other more than ``max_co_bids`` times: then there is no
"never meeting" evidence, and a high 1 − p would only say that they met. A flag is a
*tregues rreziku* (risk indicator), not proof of collusion: companies can also avoid
each other for honest reasons (capacity, specialisation, geography).
"""

import math
from itertools import combinations

import pandas as pd

from app.graph.config import RotationThresholds

PAIR_COLUMNS = [
    "company_a_id",
    "company_b_id",
    "institution_id",
    "subsector",
    "cell_tenders",
    "wins_a",
    "wins_b",
    "bids_a",
    "bids_b",
    "co_bids_cell",
    "co_bids_market",
    "alternation",
    "p_no_meeting",
    "joint_share",
    "score",
    "flagged",
    "tender_ids",
]


def p_no_meeting(n: int, a: int, b: int) -> float:
    """P(two independent random subsets of sizes a and b of n items do not overlap)."""
    if a < 0 or b < 0 or a > n or b > n:
        raise ValueError("subset sizes must be between 0 and n")
    if a + b > n:
        return 0.0
    return math.comb(n - a, b) / math.comb(n, b)


def alternation(winners: list[int]) -> float:
    """Share of consecutive wins (in date order) where the winner changed."""
    if len(winners) < 2:
        return 0.0
    changes = sum(1 for x, y in zip(winners, winners[1:], strict=False) if x != y)
    return changes / (len(winners) - 1)


def participation(tenders: pd.DataFrame, bids: pd.DataFrame) -> pd.DataFrame:
    """(tender_id, company_id) for every bid; the winner always counts as a bidder."""
    winners = tenders.dropna(subset=["winner_id"])[["tender_id", "winner_id"]].rename(
        columns={"winner_id": "company_id"}
    )
    p = pd.concat([bids[["tender_id", "company_id"]], winners], ignore_index=True)
    p = p.dropna().astype({"tender_id": int, "company_id": int}).drop_duplicates()
    return p.merge(tenders[["tender_id", "institution_id", "subsector"]], on="tender_id")


def rotation_pairs(
    tenders: pd.DataFrame, bids: pd.DataFrame, t: RotationThresholds
) -> pd.DataFrame:
    """All candidate pairs (both won ≥ min_wins_each in a cell), with ``flagged`` set.

    Tenders: tender_id, institution_id, subsector, winner_id, announced_on.
    Bids: tender_id, company_id.
    """
    tenders = tenders.dropna(subset=["institution_id", "winner_id"]).copy()
    tenders["winner_id"] = tenders["winner_id"].astype(int)
    tenders["institution_id"] = tenders["institution_id"].astype(int)
    part = participation(tenders, bids)

    # Tender sets per (company, market) and per (company, cell).
    market_sets = part.groupby(["subsector", "company_id"])["tender_id"].agg(set).to_dict()
    cell_sets = (
        part.groupby(["institution_id", "subsector", "company_id"])["tender_id"].agg(set).to_dict()
    )

    rows = []
    ordered = tenders.sort_values(["announced_on", "tender_id"])
    for (inst, sub), cell in ordered.groupby(["institution_id", "subsector"], sort=True):
        n = len(cell)
        wins = cell["winner_id"].value_counts()
        cands = sorted(int(c) for c, w in wins.items() if w >= t.min_wins_each)
        for a, b in combinations(cands, 2):
            set_a = cell_sets.get((inst, sub, a), set())
            set_b = cell_sets.get((inst, sub, b), set())
            co_cell = len(set_a & set_b)
            co_market = len(market_sets.get((sub, a), set()) & market_sets.get((sub, b), set()))
            turns = cell[cell["winner_id"].isin((a, b))]
            alt = alternation(turns["winner_id"].tolist())
            p0 = p_no_meeting(n, len(set_a), len(set_b))
            flagged = (
                co_market <= t.max_co_bids and alt >= t.min_alternation and p0 <= t.max_p_no_meeting
            )
            rows.append(
                {
                    "company_a_id": a,
                    "company_b_id": b,
                    "institution_id": int(inst),
                    "subsector": sub,
                    "cell_tenders": n,
                    "wins_a": int(wins[a]),
                    "wins_b": int(wins[b]),
                    "bids_a": len(set_a),
                    "bids_b": len(set_b),
                    "co_bids_cell": co_cell,
                    "co_bids_market": co_market,
                    "alternation": alt,
                    "p_no_meeting": p0,
                    "joint_share": (int(wins[a]) + int(wins[b])) / n,
                    "score": (1.0 - p0) * alt if co_market <= t.max_co_bids else 0.0,
                    "flagged": bool(flagged),
                    "tender_ids": [int(x) for x in turns["tender_id"]],
                }
            )
    return pd.DataFrame(rows, columns=PAIR_COLUMNS)

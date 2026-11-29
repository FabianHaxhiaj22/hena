"""Possible bid rotation: companies that take turns winning at the same buyer without
genuinely competing against each other there.

The check works per *cell* = one buyer (institution) × one market (subsector). For every
pair of companies A, B that each won at least ``min_wins_each`` tenders in the cell:

1. **No genuine competition at this buyer.** Look at the cell's tenders where *both* A
   and B bid (``co_bids_cell``) and at who won each of them:
   - A won (B bid and lost), or B won (A bid and lost);
   - a third company won (both lost): *neutral*, neither for nor against rotation.

   When A sometimes beats B **and** B sometimes beats A, the two genuinely compete:
   all those co-bids are ``contested_bids``. When only one direction occurs (one member
   always loses to the other), the losing bids look like **cover bids**, the classic
   companion of bid rotation (OECD, *Guidelines for Fighting Bid Rigging in Public
   Procurement*, 2009). They are ``cover_bids`` and count *for* rotation, not against
   it. Flag only when ``contested_bids`` ≤ ``max_contested_bids`` (default 0).

   Co-bids at other buyers are not part of the test (``co_bids_market`` is kept for
   information only). A rotation scheme shares out one buyer's contracts, and the chance
   test below is computed in the cell, so the meetings it is compared with must be
   counted in the cell too.
2. **Taking turns.** List the cell's tenders won by A or B in date order, e.g.
   A B A B A. ``alternation`` = share of consecutive wins where the winner changed
   (changes ÷ (wins − 1)). A B A B → 1.0; A A A B B B → 0.2. It is only high when both
   win about equally often: one company winning 19 times and the other 3 is not taking
   turns (at most 6 changes in 21 steps → 0.29).
3. **Not just chance.** If A and B had chosen their tenders in the cell independently,
   how likely is it that they would show *no genuine competition* at all, i.e. never
   meet, or meet only with one of them always losing? With n tenders in the cell, A
   bidding on a and B on b (cover bids included: they are real participation), the
   number of shared tenders k is hypergeometric, H(k) = C(a, k) C(n − a, b − k) / C(n, b).
   If each shared tender were an even contest between the two, all k would go the same
   way with probability q(k) = 2 × 0.5^k (q = 1 for k ≤ 1: one meeting can never show
   both beating each other). So

       p_chance = Σ_k H(k) × q(k)

   Flag only when ``p_chance`` ≤ ``max_p_chance``. Cover bids count *for* rotation: they
   are not disqualifying, and they enlarge the loser's participation, which makes "no
   genuine competition" less likely to be chance. Neutral co-bids (a third company won)
   are left out of the cell. ``p_no_meeting`` = H(0), the chance of never meeting at all,
   is kept for information (it was the whole test in graph 1.1).

``score`` = (1 − p_chance) × alternation, in [0, 1], to rank pairs. It is 0 when the pair
genuinely competed more than ``max_contested_bids`` times. A flag is a *tregues rreziku*
(risk indicator), not proof of collusion: companies can also avoid each other, or one
can keep losing to the other, for honest reasons (capacity, specialisation, price).
Cover bids in *both* directions (A covers for B and B for A) look like genuine
competition here; telling them apart needs bid-price analysis.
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
    "contested_bids",
    "cover_bids",
    "alternation",
    "p_no_meeting",
    "p_chance",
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


def p_one_way(k: int) -> float:
    """q(k): P(k even contests between two companies all go the same way) = 2 × 0.5^k."""
    return 1.0 if k <= 1 else 2.0 * 0.5**k


def p_no_competition(n: int, a: int, b: int) -> float:
    """P(no genuine competition) for independent random subsets of sizes a and b of n:
    Σ_k H(k) × q(k), with H the hypergeometric overlap distribution."""
    if a < 0 or b < 0 or a > n or b > n:
        raise ValueError("subset sizes must be between 0 and n")
    total = math.comb(n, b)
    return sum(
        math.comb(a, k) * math.comb(n - a, b - k) / total * p_one_way(k)
        for k in range(max(0, a + b - n), min(a, b) + 1)
    )


def alternation(winners: list[int]) -> float:
    """Share of consecutive wins (in date order) where the winner changed."""
    if len(winners) < 2:
        return 0.0
    changes = sum(1 for x, y in zip(winners, winners[1:], strict=False) if x != y)
    return changes / (len(winners) - 1)


def classify_co_bids(
    co: set[int], winner_of: dict[int, int], a: int, b: int
) -> tuple[int, int, int]:
    """(contested, cover, neutral) counts of A's and B's co-bids; see the module docstring."""
    a_beats_b = sum(1 for t in co if winner_of.get(t) == a)
    b_beats_a = sum(1 for t in co if winner_of.get(t) == b)
    neutral = len(co) - a_beats_b - b_beats_a
    if a_beats_b and b_beats_a:
        return a_beats_b + b_beats_a, 0, neutral
    return 0, a_beats_b + b_beats_a, neutral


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
    winner_of = dict(zip(tenders["tender_id"].astype(int), tenders["winner_id"], strict=True))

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
            co = set_a & set_b
            contested, cover, neutral = classify_co_bids(co, winner_of, a, b)
            co_market = len(market_sets.get((sub, a), set()) & market_sets.get((sub, b), set()))
            turns = cell[cell["winner_id"].isin((a, b))]
            alt = alternation(turns["winner_id"].tolist())
            # Neutral co-bid tenders (a third company won) are left out of the cell.
            n_, a_, b_ = n - neutral, len(set_a) - neutral, len(set_b) - neutral
            p0 = p_no_meeting(n_, a_, b_)
            p = p_no_competition(n_, a_, b_)
            competes = contested > t.max_contested_bids
            flagged = not competes and alt >= t.min_alternation and p <= t.max_p_chance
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
                    "co_bids_cell": len(co),
                    "co_bids_market": co_market,
                    "contested_bids": contested,
                    "cover_bids": cover,
                    "alternation": alt,
                    "p_no_meeting": p0,
                    "p_chance": p,
                    "joint_share": (int(wins[a]) + int(wins[b])) / n,
                    "score": 0.0 if competes else (1.0 - p) * alt,
                    "flagged": bool(flagged),
                    "tender_ids": [int(x) for x in turns["tender_id"]],
                }
            )
    return pd.DataFrame(rows, columns=PAIR_COLUMNS)

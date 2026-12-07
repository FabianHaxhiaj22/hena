"""Possible bid rotation, graph 1.3: a small group of companies taking turns at one buyer.

Graph 1.2 (app/graph/rotation.py, still used by risk model v2) asks whether a *pair* never
genuinely competes and alternates at least half the time. On the v3 test set it fired on
11% of all tenders and on none of the planted rotations. Two reasons are visible in its
definition, without any answer key: an alternation of 50% is what a random order of two
equal win counts gives on average, so it says little; and two-way cover bids (A covers on
B's turns, B on A's), the usual shape of a rotation scheme, count as "genuine
competition" and disqualify the pair.

Graph 1.3 starts from how rotation schemes work (OECD, *Guidelines for Fighting Bid
Rigging in Public Procurement*, 2009, and its *Detecting Bid Rigging* checklists): a
**small, stable group** of regular suppliers shares out **one buyer's contracts** in a
market; the designated winner changes from tender to tender (**turns**), and the others
often submit **cover bids** that are meant to lose, so that the tender looks competitive.

The test runs per *cell* = one buyer × one market (subsector), with the cell's tenders in
date order. Candidates are groups of 2 or 3 companies, each with at least
``min_turns_each`` wins in the cell. For each group:

1. **Turns.** The group's wins in date order, e.g. A B C A B C. A date on which two or more
   members won is left out (tenders awarded the same day, such as lots, are not turns).
   ``changes`` = how often the winner changes from one turn to the next.
2. **Turn-taking beyond chance** (``p_turns``). The exact probability that a random order
   of the same wins changes winner at least as often. One company winning 12 times and
   another 3 cannot alternate much, and the probability accounts for that.
3. **Stable small group** (``group_share``). From the group's first to its last turn, of
   the cell's tenders on which at least one member bid, the share the group won. A scheme
   holds most of the market it shares out while it runs; honest suppliers win between
   outsiders. Only tenders a member bid on count, because a subsector is not always one
   market ("Tjetër" mixes fuel, cleaning, food and repairs): tenders for things the group
   never offers say nothing about it.
4. **Cover bids, as supporting evidence** (``p_cover``). On how many of the group's turns
   another member bid and lost, compared with how often each member bids on the cell's
   tenders that *outsiders* won (rule of succession, (bids + 1) / (tenders + 2)). Honest
   competitors bid on many tenders, so meeting each other is expected; cover bidders turn
   up together on the group's own tenders. Without at least ``min_outside_tenders``
   outsider tenders there is nothing to compare with, and cover bids are not used.
5. **Combined.** Turns and covers are combined with Fisher's method (``p_combined``).
   Covers may only *support*: the group's probability is the smaller of the turns alone
   and the combination, doubled because two readings were tried
   (``p_group`` = min(1, 2 × min(p_turns, p_combined)); just ``p_turns`` when covers
   cannot be judged).
6. **Many groups tested.** ``p_adjusted`` = ``p_group`` × the number of groups tested in the
   cell (Bonferroni), so a big buyer with many suppliers does not produce flags by sheer
   number of tries. A group is *tested* when every member has at least
   ``min_turns_each`` turns and ``group_share`` ≥ ``min_group_share``. Neither depends on
   which member won which turn, which is exactly what the turn-order test shuffles, so
   leaving the other groups out of the count is valid ("independent filtering",
   Bourgon, Gentleman & Huber, PNAS 2010).

A group is **flagged** when it is tested, ``p_turns`` ≤ ``max_p_turns`` (the order itself
must lean towards rotation) and ``p_adjusted`` ≤ ``alpha``. ``strength`` is 0.5 at the threshold
and rises to 1 when the evidence is 100 times stronger than needed:
min(1, 0.5 + 0.25 × log10(alpha / p_adjusted)).

The flag covers the group's wins from its first to its last turn. A flag is a *tregues
rreziku* (risk indicator), not proof: specialised suppliers whose products a buyer orders
in a fixed cycle can also alternate, and honest regular bidders can meet often.
"""

import math
from collections import defaultdict
from functools import lru_cache
from itertools import combinations

import numpy as np
import pandas as pd

from app.graph.config import TurnTakingThresholds
from app.graph.rotation import participation

GROUP_COLUMNS = [
    "members",
    "institution_id",
    "subsector",
    "cell_tenders",
    "candidates",
    "tested",
    "wins",
    "turns",
    "changes",
    "alternation",
    "group_share",
    "outside_tenders",
    "cover_bids",
    "p_turns",
    "p_cover",
    "p_combined",
    "p_group",
    "p_adjusted",
    "strength",
    "flagged",
    "tender_ids",
]

# Exact arrangements are counted while the state space stays small; beyond it a seeded
# permutation test with this many draws is used (deterministic: fixed seed).
EXACT_STATES = 150_000
PERMUTATIONS = 20_000


@lru_cache(maxsize=200_000)
def _arrangements(counts: tuple[int, ...], last: int) -> tuple[int, ...]:
    """Ways to arrange the remaining wins, by number of winner changes (index = changes).

    ``last`` is the previous winner's index, or −1 at the start (no change possible).
    """
    if not any(counts):
        return (1,)
    out: list[int] = []
    for i, n in enumerate(counts):
        if n == 0:
            continue
        sub = _arrangements(counts[:i] + (n - 1,) + counts[i + 1 :], i)
        shift = 1 if 0 <= last != i else 0
        if len(out) < len(sub) + shift:
            out.extend([0] * (len(sub) + shift - len(out)))
        for c, ways in enumerate(sub):
            out[c + shift] += ways
    return tuple(out)


def changes(seq: list[int]) -> int:
    return sum(1 for x, y in zip(seq, seq[1:], strict=False) if x != y)


def p_turns(counts: tuple[int, ...], observed: int) -> float:
    """P(a uniformly random order of these win counts changes winner ≥ observed times)."""
    counts = tuple(sorted(c for c in counts if c > 0))
    if sum(counts) < 2:
        return 1.0
    if math.prod(c + 1 for c in counts) <= EXACT_STATES:
        dist = _arrangements(counts, -1)
        return sum(dist[observed:]) / sum(dist)
    seq = np.repeat(np.arange(len(counts)), counts)
    rng = np.random.default_rng(42)
    draws = np.array([rng.permutation(seq) for _ in range(PERMUTATIONS)])
    hits = int(((draws[:, 1:] != draws[:, :-1]).sum(axis=1) >= observed).sum())
    return (hits + 1) / (PERMUTATIONS + 1)


def p_at_least(probs: list[float], x: int) -> float:
    """P(at least x successes) for independent trials with these probabilities."""
    dist = [1.0]
    for q in probs:
        new = [0.0] * (len(dist) + 1)
        for k, v in enumerate(dist):
            new[k] += v * (1 - q)
            new[k + 1] += v * q
        dist = new
    return min(1.0, sum(dist[x:]))


def fisher(p1: float, p2: float) -> float:
    """Fisher's combination of two independent p-values: t (1 − ln t), t = p1 p2."""
    t = p1 * p2
    if t <= 0:
        return 0.0
    if t >= 1:
        return 1.0
    return min(1.0, t * (1 - math.log(t)))


def strength(p_adjusted: float, alpha: float) -> float:
    """0.5 at the threshold, 1 when the evidence is 100 times stronger than needed."""
    if p_adjusted > alpha:
        return 0.0
    if p_adjusted <= 0:
        return 1.0
    return min(1.0, 0.5 + 0.25 * math.log10(alpha / p_adjusted))


def _describe(group: tuple[int, ...], cell: dict, bidders: dict[int, set[int]]) -> dict:
    """The group's turns, share and cover bids: everything that does not need a p-value."""
    tid, win, day = cell["tid"], cell["win"], cell["day"]
    members = set(group)
    idx = sorted(i for c in group for i in cell["pos"][c])
    winners_on: dict = defaultdict(set)
    for i in idx:
        winners_on[day[i]].add(win[i])
    turns = [i for i in idx if len(winners_on[day[i]]) == 1]
    seq = [win[i] for i in turns]
    counts = tuple(seq.count(c) for c in group)
    ch = changes(seq)
    row = {
        "members": list(group),
        "institution_id": cell["institution_id"],
        "subsector": cell["subsector"],
        "cell_tenders": len(tid),
        "candidates": cell["candidates"],
        "tested": 0,
        "wins": [len(cell["pos"][c]) for c in group],
        "turns": list(counts),
        "changes": ch,
        "alternation": ch / (len(seq) - 1) if len(seq) > 1 else 0.0,
        "group_share": 0.0,
        "outside_tenders": 0,
        "cover_bids": 0,
        "p_turns": np.nan,
        "p_cover": np.nan,
        "p_combined": np.nan,
        "p_group": np.nan,
        "p_adjusted": np.nan,
        "strength": 0.0,
        "flagged": False,
        "tender_ids": [],
        "_turns": turns,
    }
    if not turns:
        return row
    lo, hi = turns[0], turns[-1]
    market = [i for i in range(lo, hi + 1) if bidders.get(tid[i], set()) & members]
    row["group_share"] = sum(1 for i in market if win[i] in members) / len(market)
    row["tender_ids"] = [int(tid[i]) for i in idx if lo <= i <= hi]
    covers = [bool(bidders.get(tid[i], set()) & (members - {win[i]})) for i in turns]
    row["cover_bids"] = int(sum(covers))
    row["outside_tenders"] = sum(1 for w in win if w not in members)
    return row


def _is_tested(row: dict, t: TurnTakingThresholds) -> bool:
    return min(row["turns"]) >= t.min_turns_each and row["group_share"] >= t.min_group_share


def _test(row: dict, cell: dict, bidders: dict[int, set[int]], m: int, t: TurnTakingThresholds):
    """Fill in the p-values, the flag and the strength of a tested group (m tested in cell)."""
    tid, win = cell["tid"], cell["win"]
    group = row["members"]
    members = set(group)
    turns = row["_turns"]
    pt = p_turns(tuple(row["turns"]), row["changes"])
    outside = [i for i in range(len(tid)) if win[i] not in members]
    if len(outside) >= t.min_outside_tenders:
        rate = {
            c: (sum(1 for i in outside if c in bidders.get(tid[i], set())) + 1) / (len(outside) + 2)
            for c in group
        }
        probs = [1 - math.prod(1 - rate[c] for c in members - {win[i]}) for i in turns]
        pc = p_at_least(probs, row["cover_bids"])
        pcomb = fisher(pt, pc)
        pg = min(1.0, 2 * min(pt, pcomb))
    else:
        pc = pcomb = np.nan
        pg = pt
    padj = min(1.0, m * pg)
    flagged = pt <= t.max_p_turns and padj <= t.alpha
    row.update(
        {
            "tested": m,
            "p_turns": pt,
            "p_cover": pc,
            "p_combined": pcomb,
            "p_group": pg,
            "p_adjusted": padj,
            "strength": strength(padj, t.alpha) if flagged else 0.0,
            "flagged": bool(flagged),
        }
    )


def turn_taking_groups(
    tenders: pd.DataFrame, bids: pd.DataFrame, t: TurnTakingThresholds
) -> pd.DataFrame:
    """Every candidate group (2 to max_group_size members, each with ≥ min_turns_each
    wins in the cell), with the test's numbers and ``flagged`` set.

    Tenders: tender_id, institution_id, subsector, winner_id, announced_on.
    Bids: tender_id, company_id.
    """
    tenders = tenders.dropna(subset=["institution_id", "winner_id"]).copy()
    tenders["winner_id"] = tenders["winner_id"].astype(int)
    tenders["institution_id"] = tenders["institution_id"].astype(int)
    tenders["tender_id"] = tenders["tender_id"].astype(int)
    part = participation(tenders, bids)
    bidders = part.groupby("tender_id")["company_id"].agg(set).to_dict()

    rows = []
    ordered = tenders.sort_values(["announced_on", "tender_id"])
    for (inst, sub), frame in ordered.groupby(["institution_id", "subsector"], sort=True):
        win = frame["winner_id"].tolist()
        pos: dict[int, list[int]] = defaultdict(list)
        for i, w in enumerate(win):
            pos[w].append(i)
        cands = sorted(c for c, p in pos.items() if len(p) >= t.min_turns_each)
        groups = [g for k in range(2, t.max_group_size + 1) for g in combinations(cands, k)]
        if not groups:
            continue
        cell = {
            "institution_id": int(inst),
            "subsector": sub,
            "tid": frame["tender_id"].tolist(),
            "win": win,
            "day": frame["announced_on"].tolist(),
            "pos": pos,
            "candidates": len(groups),
        }
        described = [_describe(g, cell, bidders) for g in groups]
        tested = [r for r in described if _is_tested(r, t)]
        for r in tested:
            _test(r, cell, bidders, len(tested), t)
        rows.extend(described)
    return pd.DataFrame(rows, columns=GROUP_COLUMNS)

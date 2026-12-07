"""Every setting of the company graph, in one place.

The graph version is a hash of this configuration plus GRAPH_CODE_VERSION, so any change
gives a new version (same scheme as the risk model's ``RiskConfig``).
"""

import hashlib
import json
from dataclasses import asdict, dataclass, field

# 1.1: shared-owner signals. 1.2: rotation judged at the buyer only; cover bids (one member
# always losing to the other) count for rotation instead of against it.
GRAPH_CODE_VERSION = "graph-1.2"


@dataclass(frozen=True)
class RotationThresholds:
    """When a pair of companies counts as a possible bid rotation at one buyer.

    A pair (A, B) is looked at inside one *cell* = one buyer (institution) and one
    market (subsector). It is flagged when all of these hold (see app/graph/rotation.py):
    """

    # Both A and B won at least this many tenders in the cell ("taking turns").
    min_wins_each: int = 2
    # In the cell, co-bids where A and B genuinely compete (each beats the other at least
    # once) at most this many. One-directional co-bids (one member always loses to the
    # other: cover bids) count for rotation, not against it.
    max_contested_bids: int = 0
    # Turn-taking: share of consecutive wins (date order) where the winner changed.
    # 1.0 = A, B, A, B …; low = A, A, A, B, B, B. Needs similar win counts.
    min_alternation: float = 0.5
    # If A and B chose their tenders in the cell independently, the probability that they
    # would show no genuine competition (never meet, or meet with one always losing).
    # Flag only when it is at most this value, i.e. when the pattern is unlikely to be
    # chance.
    max_p_chance: float = 0.25


# Graph 1.3 changes only the bid-rotation test (app/graph/turns.py) and is used by risk
# model v3. It has its own version so that GRAPH_CODE_VERSION (graph 1.2), which risk
# model v2's version depends on, and the stored graph runs stay exactly as they were.
ROTATION_CODE_VERSION = "graph-1.3"


@dataclass(frozen=True)
class TurnTakingThresholds:
    """When a small group of companies counts as taking turns at one buyer (graph 1.3).

    See app/graph/turns.py for the test and docs/explainers/graph.md for the reasoning
    behind each value. A group is flagged only when every condition holds.
    """

    # Every member must have won at least this many "turns" (wins in the cell on a date
    # when no other member also won). With two turns each, even a perfect A B A B is what
    # a random order gives one time in three, so "taking turns" cannot be told apart
    # from chance.
    min_turns_each: int = 3
    # Groups of 2 or 3 companies. Documented rotation cartels are small groups of regular
    # bidders; larger groups multiply the number of candidates (and the correction below)
    # faster than they add cases.
    max_group_size: int = 3
    # From the group's first to its last turn, of the buyer's tenders in the cell on which
    # at least one member bid, the group won at least this share: a scheme that shares
    # out a buyer's contracts holds most of them while it runs. Below half, outsiders win
    # most of the time where the group shows up, and the group does not control that
    # market. (Only tenders a member bid on count: "Tjetër" mixes many markets.)
    min_group_share: float = 0.5
    # The order of the turns on its own must already lean towards rotation: at most this
    # probability that a random order of the same wins changes winner as often. Cover
    # bids can only support turn-taking, never replace it.
    max_p_turns: float = 0.10
    # Cover bids are judged against how often each member bids on the buyer's tenders
    # that outsiders won. With fewer comparison tenders than this, a participation rate
    # cannot be estimated and cover bids are not used (the same minimum of 5 tenders the
    # project uses for repeat winners and trends).
    min_outside_tenders: int = 5
    # Family-wise error per buyer market: after correcting for every candidate group
    # tested in the cell (Bonferroni), flag only when the evidence would arise by chance
    # at most 1 time in 100. A rotation flag names companies, so false alarms are costly.
    alpha: float = 0.01


@dataclass(frozen=True)
class GraphConfig:
    rotation: RotationThresholds = field(default_factory=RotationThresholds)
    # Edge weight used by Louvain: "wins" (number of tenders won) or "value" (lekë).
    community_weight: str = "wins"
    louvain_resolution: float = 1.0
    random_state: int = 42
    # Number of top suppliers in the "top-k share" concentration measure.
    top_k: int = 3

    def as_dict(self) -> dict:
        return asdict(self)

    @property
    def version(self) -> str:
        blob = json.dumps({"code": GRAPH_CODE_VERSION, **self.as_dict()}, sort_keys=True)
        return f"{GRAPH_CODE_VERSION}-{hashlib.sha256(blob.encode()).hexdigest()[:10]}"

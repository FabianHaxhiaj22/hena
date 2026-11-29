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

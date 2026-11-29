"""Every setting of the company graph, in one place.

The graph version is a hash of this configuration plus GRAPH_CODE_VERSION, so any change
gives a new version (same scheme as the risk model's ``RiskConfig``).
"""

import hashlib
import json
from dataclasses import asdict, dataclass, field

GRAPH_CODE_VERSION = "graph-1.1"  # 1.1: shared-owner signals


@dataclass(frozen=True)
class RotationThresholds:
    """When a pair of companies counts as a possible bid rotation at one buyer.

    A pair (A, B) is looked at inside one *cell* = one buyer (institution) and one
    market (subsector). It is flagged when all of these hold:
    """

    # Both A and B won at least this many tenders in the cell ("taking turns").
    min_wins_each: int = 2
    # A and B bid in the same tender at most this many times in the whole market
    # (all buyers of that subsector): "never against each other".
    max_co_bids: int = 0
    # Turn-taking: share of consecutive wins (date order) where the winner changed.
    # 1.0 = A, B, A, B …; low = A, A, A, B, B, B. Needs similar win counts.
    min_alternation: float = 0.5
    # If A and B picked their tenders in the cell independently, the probability that
    # they would never meet. Flag only when this is at most the value below, i.e. when
    # "never meeting" is unlikely to be chance.
    max_p_no_meeting: float = 0.25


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

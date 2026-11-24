"""Every threshold and weight of the risk model, in one place.

Change a value here (or pass a modified RiskConfig) to adjust a red flag. The model
version is a hash of this configuration plus MODEL_CODE_VERSION, so any change gives
a new version.
"""

import hashlib
import json
from dataclasses import asdict, dataclass, field

MODEL_CODE_VERSION = "risk-1.0"


@dataclass(frozen=True)
class FlagThresholds:
    # Single bidder: flagged when the number of bids is at most this.
    single_bidder_max_bids: int = 1
    # Bid close to ceiling: winning bid / ceiling (fondi limit) at or above this.
    high_bid_ratio: float = 0.98
    # Short deadline: days to submit below this fraction of the median for the
    # same procedure type.
    short_deadline_fraction: float = 0.5
    # Repeat winner: within one institution and subsector, a company winning at least
    # this share of at least `repeat_winner_min_tenders` tenders, with at least
    # `repeat_winner_min_wins` wins.
    repeat_winner_share: float = 0.5
    repeat_winner_min_tenders: int = 5
    repeat_winner_min_wins: int = 4
    # Non-open procedures that count as a red flag.
    non_open_procedures: tuple[str, ...] = ("negotiated_without_notice", "request_for_proposals")
    # Split purchases: at least `split_min_count` small-value tenders by the same
    # institution in the same subsector within `split_window_days`, each between
    # `split_lower_fraction` × threshold and the threshold.
    small_value_threshold: float = 800_000.0  # lekë (assumption, configurable)
    split_lower_fraction: float = 0.8
    split_min_count: int = 3
    split_window_days: int = 30
    # Upheld appeal (institution level): the institution had at least this many upheld
    # KPP appeals decided in the `appeal_window_days` before the tender (or the tender
    # itself has one).
    appeal_min_upheld: int = 1
    appeal_window_days: int = 365


@dataclass(frozen=True)
class RiskConfig:
    flags: FlagThresholds = field(default_factory=FlagThresholds)
    # Weight of each triggered flag in the rule component (capped at 1.0).
    flag_weights: dict[str, float] = field(
        default_factory=lambda: {
            "single_bidder": 0.30,
            "high_bid_ratio": 0.25,
            "short_deadline": 0.20,
            "repeat_winner": 0.30,
            "non_open_procedure": 0.20,
            "split_purchase": 0.35,
            "upheld_appeal_institution": 0.20,
        }
    )
    # Combined raw score = rule_weight × rule component + anomaly_weight × anomaly component.
    rule_weight: float = 0.6
    anomaly_weight: float = 0.4
    # Isolation Forest.
    iforest_trees: int = 300
    iforest_min_group: int = 60  # smaller (subsector, procedure) groups are pooled
    random_state: int = 42
    # Reasons stored per tender.
    max_reasons: int = 4

    def as_dict(self) -> dict:
        d = asdict(self)
        d["flags"]["non_open_procedures"] = list(self.flags.non_open_procedures)
        return d

    @property
    def version(self) -> str:
        blob = json.dumps({"code": MODEL_CODE_VERSION, **self.as_dict()}, sort_keys=True)
        return f"{MODEL_CODE_VERSION}-{hashlib.sha256(blob.encode()).hexdigest()[:10]}"

"""Every threshold and weight of risk model v2, in one place.

The model version is a hash of this configuration, MODEL_CODE_VERSION and the graph code
version (v2 uses the graph's rotation and shared-owner code), so any change gives a new
version. Each value says where it comes from. None of them was chosen by looking at
benchmark results: see docs/explainers/risk-model.md, "Risk model v2: design choices".
"""

import hashlib
import json
from dataclasses import asdict, dataclass, field

from app.graph.config import GRAPH_CODE_VERSION, RotationThresholds
from app.risk.config import FlagThresholds

MODEL_CODE_VERSION = "risk-2.0"


@dataclass(frozen=True)
class RepeatWinnerEvidence:
    """Graded repeat-winner evidence for one company at one buyer in one subsector.

    strength = share part × count part, both 0–1:
    * share part: 0 at ``share_floor``, rising linearly to 1 at ``share_full``
    * count part: 1 − exp(−(wins − 1) / ``count_scale``): one win is no repetition (0);
      each further win adds evidence, with diminishing returns
    """

    # Median share of a buyer's tenders held by its top supplier in the real Albanian
    # health data (synthetic/calibration.json, top_supplier_share_per_buyer p50): an
    # ordinary "favourite" supplier, no evidence yet.
    share_floor: float = 0.21
    # The real 95th percentile of the same statistic: a share that only 1 in 20 real
    # buyers' top suppliers reach. Full share evidence. (v1's 50% threshold is the p90.)
    share_full: float = 0.64
    # With 2, four wins (v1's minimum) give a count part of 0.78, seven wins 0.95.
    count_scale: float = 2.0
    min_wins: int = 2


@dataclass(frozen=True)
class ConcentrationEvidence:
    """How concentrated a buyer's spending is, for tenders won by its top suppliers.

    HHI (by value) is normalised for the buyer's number of tenders n:
    (HHI − 1/n) / (1 − 1/n), so a small buyer is not concentrated just for being small.
    strength = 0 up to ``hhi_floor``, rising linearly to 1 at a normalised HHI of 1.
    """

    # "Highly concentrated" boundary of the US DOJ/FTC Horizontal Merger Guidelines
    # (2010): HHI above 2,500 on the 0–10,000 scale.
    hhi_floor: float = 0.25
    # Below 10 tenders a buyer's concentration says little. The project's calibration
    # suppresses groups under 10 for the same reason.
    min_tenders: int = 10
    # Only tenders won by one of the buyer's top-k suppliers (by value) get the signal:
    # those are the suppliers its spending is concentrated on.
    top_k: int = 3


INDICATORS = [
    # v1 red flags, unchanged thresholds and weights
    "single_bidder",
    "high_bid_ratio",
    "short_deadline",
    "non_open_procedure",
    "split_purchase",
    "upheld_appeal_institution",
    # changed: graded instead of a yes/no flag
    "repeat_winner",
    # new
    "upheld_appeal_same_winner",
    "bid_rotation",
    "shared_owner_cobid",
    "buyer_concentration",
]


@dataclass(frozen=True)
class RiskConfigV2:
    # v1 thresholds for the six v1 flags that v2 keeps as they were. The repeat_winner_*
    # fields of FlagThresholds are not used by v2 (see repeat_winner below).
    flags: FlagThresholds = field(default_factory=FlagThresholds)
    repeat_winner: RepeatWinnerEvidence = field(default_factory=RepeatWinnerEvidence)
    concentration: ConcentrationEvidence = field(default_factory=ConcentrationEvidence)
    # Bid rotation: the graph's own rule and thresholds (app/graph/rotation.py).
    rotation: RotationThresholds = field(default_factory=RotationThresholds)
    # Weight of each indicator at full strength. Indicators combine like independent
    # pieces of evidence (noisy-OR): rule = 1 − Π (1 − weight × strength).
    weights: dict[str, float] = field(
        default_factory=lambda: {
            # v1 weights, unchanged
            "single_bidder": 0.30,
            "high_bid_ratio": 0.25,
            "short_deadline": 0.20,
            "non_open_procedure": 0.20,
            "split_purchase": 0.35,
            "upheld_appeal_institution": 0.20,
            # pattern over many tenders, graded; ≈ v1's 0.30 at v1's own threshold
            "repeat_winner": 0.50,
            # official finding about this very tender
            "upheld_appeal_same_winner": 0.40,
            # cartel pattern over many tenders, graded by its probability
            "bid_rotation": 0.40,
            # register evidence that the competition in this tender is not independent
            "shared_owner_cobid": 0.40,
            # buyer-level context, not about this tender alone
            "buyer_concentration": 0.15,
        }
    )
    # raw = rule_weight × rule component + anomaly_weight × anomaly component.
    # The Isolation Forest is a secondary signal: its whole share (0.10) is less than one
    # full-strength red flag can add (≥ 0.90 × 0.15 = 0.135), so it reorders tenders
    # with similar rule evidence but cannot lift an unflagged tender over a flagged one.
    rule_weight: float = 0.90
    anomaly_weight: float = 0.10
    # Isolation Forest, as in v1.
    iforest_trees: int = 300
    iforest_min_group: int = 60
    random_state: int = 42
    # Reasons stored per tender: the largest contributions, plus the largest SHAP
    # (Isolation Forest) reason when it is not among them.
    max_reasons: int = 4

    def as_dict(self) -> dict:
        d = asdict(self)
        d["flags"]["non_open_procedures"] = list(self.flags.non_open_procedures)
        d["graph_code"] = GRAPH_CODE_VERSION
        return d

    @property
    def version(self) -> str:
        blob = json.dumps({"code": MODEL_CODE_VERSION, **self.as_dict()}, sort_keys=True)
        return f"{MODEL_CODE_VERSION}-{hashlib.sha256(blob.encode()).hexdigest()[:10]}"

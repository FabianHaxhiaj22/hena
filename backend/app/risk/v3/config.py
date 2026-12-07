"""Every threshold and weight of risk model v3, in one place.

v3 keeps v2's indicators and adds three changes, each with a domain reason written next to
its value (and in docs/explainers/risk-model.md, "Risk model v3"):

1. Bid rotation is judged with graph 1.3 (turn-taking of a small group at one buyer,
   app/graph/turns.py) instead of graph 1.2's pair test.
2. Indicators are grouped into families of related evidence; evidence from more than one
   independent family counts extra (corroboration).
3. The score combines the tender's overall risk level (rank among all tenders) with its
   rank within its subsector, instead of the subsector rank alone.

None of the values was chosen by looking at an answer key or at v3's results on the v3
test set. The model version is a hash of this configuration, MODEL_CODE_VERSION and the
graph code versions it uses, so any change gives a new version.
"""

import hashlib
import json
from dataclasses import asdict, dataclass, field

from app.graph.config import GRAPH_CODE_VERSION, ROTATION_CODE_VERSION, TurnTakingThresholds
from app.risk.config import FlagThresholds
from app.risk.v2.config import INDICATORS, ConcentrationEvidence, RepeatWinnerEvidence

MODEL_CODE_VERSION = "risk-3.0"

# The same eleven indicator codes as v2 (bid_rotation now comes from graph 1.3).
INDICATORS = list(INDICATORS)

# Families of evidence. Indicators in one family describe the same mechanism and tend to
# fire together for one innocent reason, so they add up as in v2 (noisy-OR) and do not
# corroborate each other. Families are different mechanisms: when two of them point at the
# same tender, that takes two unrelated innocent explanations at once.
FAMILIES: dict[str, tuple[str, ...]] = {
    # Restricted competition and its price consequence. A short deadline or a non-open
    # procedure keeps bidders out; a single bid at the ceiling is the result. v2's
    # limitations already note that single bidder and bid at the ceiling go together.
    "competition": ("single_bidder", "high_bid_ratio", "short_deadline", "non_open_procedure"),
    # Splitting a purchase to stay under a threshold: manipulation of the procedure's size.
    "splitting": ("split_purchase",),
    # A buyer–supplier relationship over many tenders.
    "supplier": ("repeat_winner",),
    # Bidders that are not independent of each other: a rotation group or sister companies.
    "collusion": ("bid_rotation", "shared_owner_cobid"),
    # An official finding about this very tender that did not change the award.
    "appeal": ("upheld_appeal_same_winner",),
    # Context about the buyer, not about this tender. Added as in v2, but it never counts
    # as corroboration: a buyer's history or concentration is shared by all its tenders.
    "context": ("upheld_appeal_institution", "buyer_concentration"),
}
CONTEXT_FAMILY = "context"
FAMILY_OF: dict[str, str] = {code: f for f, codes in FAMILIES.items() for code in codes}


@dataclass(frozen=True)
class RiskConfigV3:
    # The ten indicators other than bid rotation are computed exactly as in v2 (same code,
    # same thresholds).
    flags: FlagThresholds = field(default_factory=FlagThresholds)
    repeat_winner: RepeatWinnerEvidence = field(default_factory=RepeatWinnerEvidence)
    concentration: ConcentrationEvidence = field(default_factory=ConcentrationEvidence)
    # Bid rotation, graph 1.3 (app/graph/config.py, TurnTakingThresholds).
    rotation: TurnTakingThresholds = field(default_factory=TurnTakingThresholds)
    weights: dict[str, float] = field(
        default_factory=lambda: {
            # v2 weights, unchanged
            "single_bidder": 0.30,
            "high_bid_ratio": 0.25,
            "short_deadline": 0.20,
            "non_open_procedure": 0.20,
            "split_purchase": 0.35,
            "upheld_appeal_institution": 0.20,
            "repeat_winner": 0.50,
            "upheld_appeal_same_winner": 0.40,
            "shared_owner_cobid": 0.40,
            "buyer_concentration": 0.15,
            # Graph 1.3 fires only when the turn-taking survives a 1% family-wise error per
            # buyer market, and bid rotation is a cartel offence in its own right (the first
            # form of bid rigging the OECD guidelines list). At full strength it carries
            # what the strongest v2 indicator carries (repeat winner, 0.50); at the
            # threshold (strength 0.5) it adds 0.25, less than one full v1 red flag.
            "bid_rotation": 0.50,
        }
    )
    # Corroboration: in the additive (log) form of the evidence, every tender-level family
    # after the strongest counts (1 + corroboration) times. With 1.0 a second independent
    # family counts double. Without labelled cases the size of this effect cannot be
    # estimated, so the simplest round value is used. What it means: two full-strength
    # red flags from different families (e.g. single bidder 0.30 + split purchase 0.35)
    # outrank the strongest single indicator at full strength (0.50). One family alone
    # scores exactly as in v2.
    corroboration: float = 1.0
    # raw = rule_weight × rule + anomaly_weight × anomaly, as in v2: the Isolation Forest
    # stays a 10% secondary signal (close to random in every benchmark so far).
    rule_weight: float = 0.90
    anomaly_weight: float = 0.10
    # score = percentile among all tenders of
    #     overall_weight × (rank of raw among all tenders)
    #   + (1 − overall_weight) × (rank of raw within the subsector).
    # The overall rank says how much evidence the tender has; the subsector rank says how
    # unusual that evidence is in its market. There are no labels to prefer one view, so
    # they get equal weights (the robust default for combining standardised predictors
    # without a criterion to fit: Dawes 1979; Wainer 1976).
    overall_weight: float = 0.5
    # Isolation Forest, as in v1 and v2.
    iforest_trees: int = 300
    iforest_min_group: int = 60
    random_state: int = 42
    max_reasons: int = 4

    def as_dict(self) -> dict:
        d = asdict(self)
        d["flags"]["non_open_procedures"] = list(self.flags.non_open_procedures)
        d["families"] = {f: list(c) for f, c in FAMILIES.items()}
        d["graph_code"] = GRAPH_CODE_VERSION
        d["rotation_code"] = ROTATION_CODE_VERSION
        return d

    @property
    def version(self) -> str:
        blob = json.dumps({"code": MODEL_CODE_VERSION, **self.as_dict()}, sort_keys=True)
        return f"{MODEL_CODE_VERSION}-{hashlib.sha256(blob.encode()).hexdigest()[:10]}"

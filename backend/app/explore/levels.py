"""Risk levels shown in the app, and the risk model version the platform reads.

The app's model is the frozen v3 when its scores are stored, otherwise the frozen v2. Both
scores are percentiles (v2 within the tender's subsector; v3 half overall, half within the
subsector), 0–100, so the levels are bands of that ranking:

* **i lartë**: score ≥ 90, the top 10% of its subsector. This is the operating point
  every benchmark report uses ("recall in the top 10%").
* **i mesëm**: 70 ≤ score < 90, the next 20%.
* **i ulët**: score < 70.

The bands are a display choice. They change no score and were not tuned on any answer
key. Because the score is a ranking, about 10% of every subsector is "i lartë" by
construction: the level says "riskier than most of its peers", not "corrupt".
"""

from sqlalchemy import ColumnElement, and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.models import RiskScore

HIGH = 90.0
MEDIUM = 70.0

# code, label, lower bound (inclusive)
LEVELS: list[tuple[str, str, float]] = [
    ("larte", "i lartë", HIGH),
    ("mesem", "i mesëm", MEDIUM),
    ("ulet", "i ulët", 0.0),
]
LEVEL_LABELS = {code: label for code, label, _ in LEVELS}
V2_PREFIX = "risk-2."
V3_PREFIX = "risk-3."
# Stored risk models. v3 is the app's model on every page when its scores are stored; v2
# is stored next to it, the tender search (and its CSV export) can switch to it, and the
# what-if page ("Eksploro modelin") explores it.
MODEL_PREFIXES = {"v2": V2_PREFIX, "v3": V3_PREFIX}
DEFAULT_MODEL = "v3"
FALLBACK_MODEL = "v2"


def level(score: float | None) -> str | None:
    if score is None:
        return None
    for code, _, lower in LEVELS:
        if score >= lower:
            return code
    return "ulet"


def level_condition(col, code: str) -> ColumnElement[bool]:
    if code == "larte":
        return col >= HIGH
    if code == "mesem":
        return and_(col >= MEDIUM, col < HIGH)
    return col < MEDIUM


def levels_condition(col, codes: list[str]) -> ColumnElement[bool]:
    return or_(*(level_condition(col, c) for c in codes))


def level_case(col):
    """SQL expression giving the level code of a score column."""
    return case((col >= HIGH, "larte"), (col >= MEDIUM, "mesem"), else_="ulet")


def _latest(db: Session, prefix: str) -> str | None:
    return db.scalar(
        select(RiskScore.model_version)
        .where(RiskScore.model_version.like(f"{prefix}%"))
        .group_by(RiskScore.model_version)
        .order_by(func.max(RiskScore.computed_at).desc(), RiskScore.model_version.desc())
        .limit(1)
    )


def app_model(db: Session) -> str:
    """The app's model: v3 when its scores are stored, otherwise v2."""
    return DEFAULT_MODEL if _latest(db, MODEL_PREFIXES[DEFAULT_MODEL]) else FALLBACK_MODEL


def risk_version(db: Session, model: str | None = None) -> str | None:
    """The latest stored version of a risk model ("v2" or "v3"), or of the app's model
    when none is named: v3 when stored, otherwise v2."""
    if model is None:
        return _latest(db, MODEL_PREFIXES[DEFAULT_MODEL]) or _latest(
            db, MODEL_PREFIXES[FALLBACK_MODEL]
        )
    return _latest(db, MODEL_PREFIXES[model])

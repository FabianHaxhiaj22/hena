"""What-if exploration ("Eksploro modelin"): re-rank tenders under other weights and
thresholds of risk model v2.

Exploration only. Both endpoints read the stored v2 values and compute in memory; they
never write to the database, never change the frozen v2 scores and never read an answer
key. POST is used for /rank only because the settings do not fit a query string well;
it changes nothing.
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_active_user
from app.models import User
from app.whatif import engine

router = APIRouter(prefix="/api/whatif", tags=["whatif"])

NOTICE = (
    "Eksplorim: kjo është një renditje provë. Pikët e modelit v2 (i ngrirë) nuk "
    "ndryshojnë dhe asgjë nuk ruhet."
)
NO_MODEL = "Modeli v2 nuk është llogaritur ende."


class RankIn(BaseModel):
    weights: dict[str, float] = Field(default_factory=dict)
    thresholds: dict[str, float] = Field(default_factory=dict)
    anomaly_weight: float | None = None
    top_n: int = Field(default=engine.TOP_N, ge=10, le=200)


@router.get("/meta")
def whatif_meta(db: Session = Depends(get_db), _: User = Depends(get_active_user)) -> dict:
    return {**engine.meta(engine.load_base(db)), "notice": NOTICE}


@router.post("/rank")
def whatif_rank(
    body: RankIn, db: Session = Depends(get_db), _: User = Depends(get_active_user)
) -> dict:
    try:
        settings = engine.make_settings(body.weights, body.thresholds, body.anomaly_weight)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    base = engine.load_base(db)
    if base is None:
        raise HTTPException(404, NO_MODEL)
    return {**engine.compare(base, settings, body.top_n), "notice": NOTICE}

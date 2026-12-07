"""What-if exploration ("Eksploro modelin"): re-rank tenders under other settings of risk
model v3 (the app's model, default) or v2 (the previous one, ``model=v2``).

Exploration only. Both endpoints read the stored values of the frozen model and compute in
memory; they never write to the database, never change the frozen scores and never read
an answer key. POST is used for /rank only because the settings do not fit a query string
well; it changes nothing.
"""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_active_user
from app.models import User
from app.whatif import engine

router = APIRouter(prefix="/api/whatif", tags=["whatif"])

Model = Literal["v3", "v2"]


def notice(model: str) -> str:
    return (
        f"Eksplorim: kjo është një renditje provë. Pikët e modelit {model} (i ngrirë) nuk "
        "ndryshojnë dhe asgjë nuk ruhet."
    )


def no_model(model: str) -> str:
    return f"Modeli {model} nuk është llogaritur ende."


class RankIn(BaseModel):
    model: Model = engine.DEFAULT_MODEL
    weights: dict[str, float] = Field(default_factory=dict)
    thresholds: dict[str, float] = Field(default_factory=dict)
    anomaly_weight: float | None = None
    # v3 only
    corroboration: float | None = None
    overall_weight: float | None = None
    top_n: int = Field(default=engine.TOP_N, ge=10, le=200)


@router.get("/meta")
def whatif_meta(
    model: Model = Query(engine.DEFAULT_MODEL),
    db: Session = Depends(get_db),
    _: User = Depends(get_active_user),
) -> dict:
    return {**engine.meta(engine.load_base(db, model), model), "notice": notice(model)}


@router.post("/rank")
def whatif_rank(
    body: RankIn, db: Session = Depends(get_db), _: User = Depends(get_active_user)
) -> dict:
    try:
        settings = engine.make_settings(
            body.model,
            body.weights,
            body.thresholds,
            body.anomaly_weight,
            body.corroboration,
            body.overall_weight,
        )
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    base = engine.load_base(db, body.model)
    if base is None:
        raise HTTPException(404, no_model(body.model))
    return {**engine.compare(base, settings, body.top_n), "notice": notice(body.model)}

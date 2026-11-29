"""Subsector classifier API: the latest evaluation, and a prediction for any title."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.classifier import service
from app.classifier.run import KIND
from app.db import get_db
from app.deps import get_active_user
from app.models import AiRun, Dataset, User
from app.risk.subsector import classify as keyword_classify

router = APIRouter(prefix="/api/classifier", tags=["classifier"])

NOT_TRAINED = "Klasifikuesi nuk është trajnuar ende (mungon korpusi i titujve)."


def latest_run(db: Session, kind: str) -> AiRun | None:
    return db.scalars(
        select(AiRun)
        .where(AiRun.dataset == Dataset.demo, AiRun.kind == kind)
        .order_by(AiRun.computed_at.desc(), AiRun.id.desc())
        .limit(1)
    ).first()


@router.get("")
def summary(db: Session = Depends(get_db), _: User = Depends(get_active_user)) -> dict:
    """Held-out evaluation (accuracy, confusion matrices) of the latest classifier run."""
    run = latest_run(db, KIND)
    if run is None:
        return {"computed": False}
    return {
        "computed": True,
        "model_version": run.model_version,
        "computed_at": run.computed_at,
        "config": run.config,
        "report": run.report,
    }


class PredictIn(BaseModel):
    title: str = Field(min_length=1, max_length=500)


@router.post("/predict")
def predict(body: PredictIn, _: User = Depends(get_active_user)) -> dict:
    """Subsector of one title, by the classifier and by the keyword rules (title only)."""
    model = service.get_model()
    if model is None:
        raise HTTPException(404, NOT_TRAINED)
    rule, how = keyword_classify(body.title, None)
    return {
        "title": body.title,
        "model_version": model.version,
        "classifier": model.predict([body.title])[0],
        "keyword": {"subsector": rule, "decided_by": how},
    }

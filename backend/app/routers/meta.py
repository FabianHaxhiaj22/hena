from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_active_user
from app.models import Appeal, Company, Dataset, Institution, Subsector, Tender, User

router = APIRouter(prefix="/api", tags=["meta"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/subsectors")
def subsectors(
    db: Session = Depends(get_db), _: User = Depends(get_active_user)
) -> list[dict[str, str]]:
    rows = db.scalars(select(Subsector).order_by(Subsector.sort_order))
    return [{"code": r.code, "name": r.name_sq} for r in rows]


@router.get("/stats/overview")
def overview(db: Session = Depends(get_db), _: User = Depends(get_active_user)) -> dict:
    """Row counts of the synthetic dataset shown in the app (Dataset.demo = fictional)."""

    def count(model) -> int:  # noqa: ANN001
        return (
            db.scalar(select(func.count()).select_from(model).where(model.dataset == Dataset.demo))
            or 0
        )

    return {
        "tenders": count(Tender),
        "companies": count(Company),
        "institutions": count(Institution),
        "appeals": count(Appeal),
    }

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_active_user
from app.models import Appeal, Company, Dataset, Institution, Subsector, Tender, User

router = APIRouter(prefix="/api", tags=["meta"])


@router.get("/health")
def health() -> dict[str, str]:
    """Liveness: the process answers. Used by the Docker healthcheck."""
    return {"status": "ok"}


@router.get("/health/ready")
def ready(response: Response, db: Session = Depends(get_db)) -> dict[str, str]:
    """Readiness: the API can serve real requests (the database answers). Probed from
    outside by the blackbox exporter; 503 while the database is unreachable."""
    try:
        db.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001 - any DB failure means "not ready"
        response.status_code = 503
        return {"status": "unavailable", "database": "down"}
    return {"status": "ok", "database": "up"}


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

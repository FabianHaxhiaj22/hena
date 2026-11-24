"""Database access. The schema is the backend's (backend/app/models.py), applied by
Alembic; the pipeline never creates or alters tables itself."""

from contextlib import contextmanager
from datetime import UTC, datetime

from app.models import PipelineRun
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker


def make_sessionmaker(database_url: str) -> sessionmaker[Session]:
    kwargs: dict = {"pool_pre_ping": True}
    if database_url.startswith("sqlite"):
        kwargs = {}
    engine = create_engine(database_url, **kwargs)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@contextmanager
def pipeline_run(db: Session, kind: str, params: dict | None = None):
    """Record a run (status, stats) in pipeline_runs; marks it failed on errors."""
    run = PipelineRun(kind=kind, status="running", params=params or {}, stats={})
    db.add(run)
    db.commit()
    try:
        yield run
    except BaseException as exc:
        db.rollback()
        run.status = "failed"
        run.stats = {**(run.stats or {}), "error": f"{type(exc).__name__}: {exc}"}
        run.finished_at = datetime.now(UTC)
        db.add(run)
        db.commit()
        raise
    run.status = "finished"
    run.finished_at = datetime.now(UTC)
    db.commit()

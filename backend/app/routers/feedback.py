"""Human-in-the-loop feedback: analysts label tenders, the team sees how the labels
compare with the model, and the app suggests which tenders to review next.

Only analysts and admins can read or write labels; viewers never see a label or a note.
Labels are collected for a future model only and never change the frozen v2 scores.
"""

import csv
import io

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import require_analyst
from app.explore.levels import HIGH, LEVEL_LABELS, risk_version
from app.feedback import service
from app.models import NOTE_MAX, Dataset, FeedbackLabel, Tender, User
from app.routers.explore import CSV_NOTICE, _safe

router = APIRouter(prefix="/api", tags=["feedback"])

NOTICE = (
    "Vlerësimet mblidhen vetëm për një model të ardhshëm. Ato nuk e ndryshojnë rezultatin "
    "e modelit v2."
)


class LabelIn(BaseModel):
    label: FeedbackLabel
    note: str | None = Field(default=None, max_length=NOTE_MAX)

    @field_validator("note")
    @classmethod
    def _clean(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None


def _tender(db: Session, tender_id: int) -> Tender:
    t = db.get(Tender, tender_id)
    if t is None or t.dataset != Dataset.demo:
        raise HTTPException(404, "Tenderi nuk u gjet.")
    return t


def _payload(db: Session, tender_id: int, me: User) -> dict:
    return {
        **service.tender_labels(db, tender_id, me),
        "note_max": NOTE_MAX,
        "notice": NOTICE,
    }


@router.get("/tenders/{tender_id:int}/labels")
def get_labels(
    tender_id: int, db: Session = Depends(get_db), me: User = Depends(require_analyst)
) -> dict:
    """The user's own label and the other analysts' labels of one tender."""
    _tender(db, tender_id)
    return _payload(db, tender_id, me)


@router.post("/tenders/{tender_id:int}/labels")
def put_label(
    tender_id: int,
    body: LabelIn,
    db: Session = Depends(get_db),
    me: User = Depends(require_analyst),
) -> dict:
    """Create or change the user's own label (one per user and tender)."""
    t = _tender(db, tender_id)
    service.save_label(db, t, me, body.label, body.note, risk_version(db))
    return _payload(db, tender_id, me)


@router.delete("/tenders/{tender_id:int}/labels")
def remove_label(
    tender_id: int, db: Session = Depends(get_db), me: User = Depends(require_analyst)
) -> dict:
    """Withdraw the user's own label. Other analysts' labels stay."""
    _tender(db, tender_id)
    if not service.delete_label(db, tender_id, me):
        raise HTTPException(404, "Nuk keni vlerësim për këtë tender.")
    return _payload(db, tender_id, me)


@router.get("/feedback/summary")
def feedback_summary(db: Session = Depends(get_db), _: User = Depends(require_analyst)) -> dict:
    return {**service.summary(db, risk_version(db)), "notice": NOTICE}


@router.get("/feedback/next")
def feedback_next(
    limit: int = Query(15, ge=1, le=service.NEXT_LIMIT_MAX),
    db: Session = Depends(get_db),
    me: User = Depends(require_analyst),
) -> dict:
    """Active learning: the tenders to review next, closest to the "i lartë" threshold."""
    version = risk_version(db)
    return {
        "model_version": version,
        "threshold": HIGH,
        "items": service.next_to_review(db, version, me, limit),
    }


@router.get("/feedback/export.csv")
def feedback_export(db: Session = Depends(get_db), _: User = Depends(require_analyst)) -> Response:
    """Every label, with the score the analyst saw and today's score, for a future model."""
    version = risk_version(db)
    buf = io.StringIO()
    for line in [*CSV_NOTICE, NOTICE]:
        buf.write(f"# {line}\n")
    buf.write(f"# Modeli i rrezikut sot: {version or 'pa llogaritur'}\n")
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(
        [
            "kodi_tenderit",
            "titulli",
            "vleresimi",
            "vleresimi_tekst",
            "shenimi",
            "perdoruesi",
            "modeli_kur_u_vleresua",
            "rezultati_kur_u_vleresua",
            "rezultati_sot",
            "niveli_sot",
            "vleresuar_me",
            "ndryshuar_me",
        ]
    )
    for r in service.export_rows(db, version):
        w.writerow(
            [
                _safe(r["tender_key"]),
                _safe(r["title"]),
                r["label"],
                r["label_text"],
                _safe(r["note"]),
                _safe(r["user"]),
                _safe(r["model_version"]),
                "" if r["score_at_label"] is None else round(r["score_at_label"], 1),
                "" if r["score_now"] is None else round(r["score_now"], 1),
                LEVEL_LABELS.get(r["level_now"] or "", ""),
                r["created_at"].isoformat() if r["created_at"] else "",
                r["updated_at"].isoformat() if r["updated_at"] else "",
            ]
        )
    body = "﻿" + buf.getvalue()  # BOM, so spreadsheets read ë and ç
    return Response(
        content=body.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="hena-vleresimet.csv"',
            "Cache-Control": "no-store",
        },
    )

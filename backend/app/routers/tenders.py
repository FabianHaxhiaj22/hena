"""Per-tender AI outputs: criteria document and its analysis, "Ma shpjego", and the
tender dossier (PDF).

All endpoints need a logged-in user. The LLM status never contains the API key.
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_active_user
from app.documents.run import KIND as DOCUMENT_KIND
from app.dossier import content as dossier_content
from app.dossier import pdf as dossier_pdf
from app.explain import facts as facts_mod
from app.explain import llm as explain_llm
from app.explain import template
from app.llm.client import get_client, llm_status, reason_code
from app.models import (
    Dataset,
    DocumentAnalysis,
    Tender,
    TenderDocument,
    TenderExplanation,
    User,
)
from app.routers.classifier import latest_run

router = APIRouter(prefix="/api", tags=["tenders"])

NOT_FOUND = "Tenderi nuk u gjet."


def get_tender(db: Session, tender_id: int) -> Tender:
    t = db.get(Tender, tender_id)
    if t is None or t.dataset != Dataset.demo:
        raise HTTPException(404, NOT_FOUND)
    return t


@router.get("/llm/status")
def status(_: User = Depends(get_active_user)) -> dict:
    """Which mode the LLM features use now: "llm" (provider, model) or "rules"."""
    return llm_status().as_dict()


@router.get("/tenders/lookup")
def lookup(
    key: str = Query(min_length=3, max_length=64),
    db: Session = Depends(get_db),
    _: User = Depends(get_active_user),
) -> dict:
    """Find a tender by its key (e.g. SIN-T-000123) or reference number."""
    k = key.strip().upper()
    t = db.scalars(
        select(Tender).where(
            Tender.dataset == Dataset.demo,
            (Tender.source_tender_id == k) | (Tender.reference_number == k),
        )
    ).first()
    if t is None:
        raise HTTPException(404, NOT_FOUND)
    has_doc = (
        db.scalar(select(TenderDocument.id).where(TenderDocument.tender_id == t.id)) is not None
    )
    return {"id": t.id, "key": t.source_tender_id, "title": t.title, "has_document": has_doc}


def _analysis(a: DocumentAnalysis) -> dict:
    return {
        "mode": a.mode,
        "provider": a.provider,
        "llm_model": a.llm_model,
        "model_version": a.model_version,
        "item": a.item,
        "quantity": float(a.quantity) if a.quantity is not None else None,
        "unit": a.unit,
        "quantity_evidence": a.quantity_evidence,
        "unit_price": float(a.unit_price) if a.unit_price is not None else None,
        "tailored": a.tailored,
        "tailored_requirements": a.tailored_requirements or [],
        "fallback_reason": a.fallback_reason,
        "computed_at": a.computed_at,
    }


@router.get("/tenders/{tender_id}/document")
def document(
    tender_id: int, db: Session = Depends(get_db), _: User = Depends(get_active_user)
) -> dict:
    """The tender's criteria document and every stored analysis of it (rules / LLM)."""
    t = get_tender(db, tender_id)
    doc = db.scalars(select(TenderDocument).where(TenderDocument.tender_id == t.id)).first()
    if doc is None:
        raise HTTPException(404, "Ky tender nuk ka dokument kriteresh.")
    analyses = db.scalars(
        select(DocumentAnalysis)
        .where(DocumentAnalysis.document_id == doc.id)
        .order_by(DocumentAnalysis.mode)
    ).all()
    return {
        "tender": {"id": t.id, "key": t.source_tender_id, "title": t.title},
        "document": {"key": doc.doc_key, "kind": doc.kind, "text": doc.text},
        "analyses": [_analysis(a) for a in analyses],
        "note": "Dokument sintetik; markat dhe modelet janë të trilluara.",
    }


@router.get("/documents")
def documents_summary(db: Session = Depends(get_db), _: User = Depends(get_active_user)) -> dict:
    """Summary of the latest document-analysis run."""
    run = latest_run(db, DOCUMENT_KIND)
    if run is None:
        return {"computed": False}
    return {
        "computed": True,
        "mode": run.mode,
        "model_version": run.model_version,
        "computed_at": run.computed_at,
        "report": run.report,
    }


@router.get("/tenders/{tender_id}/explanation")
def explanation(
    tender_id: int,
    mode: str = Query("auto", pattern="^(auto|template)$"),
    db: Session = Depends(get_db),
    _: User = Depends(get_active_user),
) -> dict:
    """ "Ma shpjego": plain-Albanian explanation, built only from the tender's facts.

    mode=auto uses the LLM when configured (cached per set of facts), else the template;
    mode=template always uses the template. ``fallback_reason`` is a code from
    ``app.llm.client.REASONS`` (the frontend has the Albanian text), never error text.
    """
    t = get_tender(db, tender_id)
    facts = facts_mod.gather(db, t)
    digest = facts_mod.digest(facts)
    base = template.paragraphs(facts)
    result = {
        "tender": {"id": t.id, "key": t.source_tender_id},
        "facts": facts,
        "facts_sha256": digest,
        "disclaimer": template.DISCLAIMER,
    }
    client = get_client() if mode == "auto" else None
    if client is None:
        reason = None if mode == "template" else reason_code(llm_status().reason)
        return {
            **result,
            "mode": "template",
            "paragraphs": [*base, template.DISCLAIMER],
            "fallback_reason": reason,
            "cached": False,
        }
    cached = db.scalars(
        select(TenderExplanation).where(
            TenderExplanation.tender_id == t.id,
            TenderExplanation.facts_sha256 == digest,
            TenderExplanation.mode == "llm",
            TenderExplanation.llm_model == client.model,
        )
    ).first()
    if cached is not None:
        return {
            **result,
            "mode": "llm",
            "provider": cached.provider,
            "llm_model": cached.llm_model,
            "paragraphs": cached.text.split("\n\n"),
            "fallback_reason": None,
            "cached": True,
        }
    paras, problem = explain_llm.write(client, facts, base)
    if problem is None:
        db.add(
            TenderExplanation(
                tender_id=t.id,
                facts_sha256=digest,
                mode="llm",
                provider=client.provider,
                llm_model=client.model,
                text="\n\n".join(paras),
            )
        )
        db.commit()
    return {
        **result,
        "mode": "llm" if problem is None else "template",
        "provider": client.provider,
        "llm_model": client.model,
        "paragraphs": paras,
        "fallback_reason": problem,
        "cached": False,
    }


@router.get("/tenders/{tender_id:int}/dossier.pdf")
def dossier(
    tender_id: int, db: Session = Depends(get_db), _: User = Depends(get_active_user)
) -> Response:
    """The tender's dossier as a PDF: verdict, reasons, evidence, network signals,
    document, "Ma shpjego", facts and a methodology note. Every logged-in role may download
    it. It never calls the LLM and never contains analyst labels or notes."""
    get_tender(db, tender_id)
    data = dossier_content.build(db, tender_id)
    body = dossier_pdf.render(data)
    name = dossier_content.filename(data)
    return Response(
        content=body,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Cache-Control": "no-store",
        },
    )

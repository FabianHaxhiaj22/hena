"""Everything an explanation may say about a tender, read from the database.

The explanation never uses anything outside this dictionary. Its hash identifies the
cached LLM text: when a fact changes (a new risk run, a new document analysis), the old
text is no longer used.
"""

import hashlib
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.explore.levels import V3_PREFIX, risk_version
from app.models import (
    SUBSECTORS,
    Appeal,
    Company,
    DocumentAnalysis,
    Institution,
    LabelSource,
    NetworkTenderSignal,
    RedFlag,
    RiskScore,
    SubsectorLabel,
    Tender,
)

NAMES = dict(SUBSECTORS)


def _f(v) -> float | None:
    return None if v is None else round(float(v), 4)


def gather(db: Session, tender: Tender) -> dict:
    inst = db.get(Institution, tender.institution_id) if tender.institution_id else None
    winner = db.get(Company, tender.winner_company_id) if tender.winner_company_id else None
    facts: dict = {
        "tender": {
            "key": tender.source_tender_id,
            "title": tender.title,
            "institution": inst.name if inst else None,
            "procedure": tender.procedure_type_raw,
            "winner": winner.name if winner else None,
            "winning_bid": _f(tender.winning_bid),
            "ceiling": _f(tender.ceiling_value),
            "num_bidders": tender.num_bidders,
            "year": tender.announced_on.year if tender.announced_on else None,
        }
    }
    # The app's model (v3 when stored, otherwise v2): the same score the tender page shows.
    version = risk_version(db)
    risk = (
        db.scalars(
            select(RiskScore).where(
                RiskScore.tender_id == tender.id, RiskScore.model_version == version
            )
        ).first()
        if version
        else None
    )
    if risk is not None:
        facts["risk"] = {
            "model_version": risk.model_version,
            # v3's score is half the rank among all tenders, half within the subsector.
            "ranking": "overall_and_subsector"
            if risk.model_version.startswith(V3_PREFIX)
            else "subsector",
            "score": round(risk.score),
            "subsector": NAMES.get(risk.subsector_code or "", risk.subsector_code),
            "reasons": [
                {
                    "kind": r.get("kind"),
                    "code": r.get("code"),
                    "label": r.get("label"),
                    "display": r.get("display"),
                }
                for r in (risk.reasons or [])
            ],
        }
    model_label = db.scalars(
        select(SubsectorLabel)
        .where(
            SubsectorLabel.tender_id == tender.id, SubsectorLabel.label_source == LabelSource.model
        )
        .order_by(SubsectorLabel.created_at.desc(), SubsectorLabel.id.desc())
        .limit(1)
    ).first()
    if model_label is not None:
        facts["classifier"] = {
            "subsector": NAMES.get(model_label.subsector_code, model_label.subsector_code),
            "confidence": _f(model_label.confidence),
        }
    net = db.scalars(
        select(NetworkTenderSignal)
        .where(NetworkTenderSignal.tender_id == tender.id)
        .order_by(NetworkTenderSignal.computed_at.desc(), NetworkTenderSignal.id.desc())
        .limit(1)
    ).first()
    if net is not None:
        rotation, partner_id = bool(net.rotation_flag), net.rotation_partner_id
        if version and version.startswith(V3_PREFIX):
            # v3 judges rotation with graph 1.3 (a group taking turns), stored on its flag.
            flag = db.scalars(
                select(RedFlag).where(
                    RedFlag.tender_id == tender.id,
                    RedFlag.model_version == version,
                    RedFlag.flag_code == "bid_rotation",
                )
            ).first()
            rotation = bool(flag and flag.triggered)
            partners = ((flag.evidence or {}).get("partner_ids") or []) if rotation else []
            partner_id = int(partners[0]) if partners else None
        partner = db.get(Company, partner_id) if partner_id else None
        facts["network"] = {
            "rotation": rotation,
            "rotation_partner": partner.name if partner else None,
            "shared_owner_cobid": bool(net.shared_owner_cobid),
            "buyer_hhi": _f(net.buyer_hhi),
            "winner_share_value": _f(net.winner_share_value),
        }
    analyses = db.scalars(
        select(DocumentAnalysis)
        .where(DocumentAnalysis.tender_id == tender.id)
        .order_by(DocumentAnalysis.computed_at.desc(), DocumentAnalysis.id.desc())
    ).all()
    if analyses:
        a = next((x for x in analyses if x.mode == "llm" and x.quantity is not None), analyses[0])
        facts["document"] = {
            "mode": a.mode,
            "item": a.item,
            "quantity": _f(a.quantity),
            "unit": a.unit,
            "unit_price": _f(a.unit_price),
            "tailored": [
                {"text": r.get("text"), "brand": r.get("brand")}
                for r in (a.tailored_requirements or [])
            ],
        }
    upheld = db.scalars(
        select(Appeal).where(Appeal.tender_id == tender.id, Appeal.upheld.is_(True))
    ).all()
    facts["appeals_upheld"] = len(upheld)
    return facts


def digest(facts: dict) -> str:
    body = json.dumps(facts, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()

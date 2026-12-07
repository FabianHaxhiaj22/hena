"""Platform pages: tender search and CSV export, tender detail, company profile,
institutions (leaderboard and detail) and the dashboard summary.

Read-only. Every number comes from the app's frozen risk model run (v3 when stored,
otherwise v2; the tender search can switch to v2), the latest company-graph run, the
classifier labels and the document analyses already in the database. All endpoints need a
logged-in user. Results are risk indicators, not proof.
"""

import csv
import io
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.db import get_db
from app.deps import get_active_user
from app.explore import evidence, trends
from app.explore import rotation as rotation_groups
from app.explore.levels import (
    HIGH,
    LEVEL_LABELS,
    LEVELS,
    MEDIUM,
    MODEL_PREFIXES,
    app_model,
    level,
    level_case,
    risk_version,
)
from app.explore.search import (
    SUBSECTOR_NAMES,
    VALUE,
    TenderFilters,
    base_query,
    fired_flags,
    item,
    ordered,
)
from app.models import (
    Appeal,
    Bid,
    Company,
    Dataset,
    DocumentAnalysis,
    Institution,
    LabelSource,
    NetworkCompanySignal,
    NetworkInstitutionSignal,
    NetworkRotationPair,
    NetworkTenderSignal,
    RedFlag,
    RiskScore,
    SubsectorLabel,
    Tender,
    TenderDocument,
    User,
)
from app.routers.network import (
    _counterparts,
    _pair,
    _pair_query,
    _shared_owner_with,
)
from app.routers.network import latest_run as latest_graph_run

router = APIRouter(prefix="/api", tags=["explore"])

DISCLAIMER = "Rezultati tregon sinjale rreziku, jo provë korrupsioni."
CSV_NOTICE = [
    "Hëna: tregues rreziku në prokurimet publike të shëndetësisë.",
    "Të dhëna sintetike, të modeluara sipas statistikave reale të prokurimeve. Të gjitha "
    "institucionet, kompanitë, NIPT-et dhe tenderët janë fiktivë.",
    "Statistikat e kalibrimit: Veljanov, Z. & Fazekas, M. (2026), Public Procurement, "
    "Companies, and Contracting Networks, Mendeley Data, v2, doi:10.17632/nfhtfwn5nk.2, "
    "licenca CC BY-NC-SA 4.0 (https://creativecommons.org/licenses/by-nc-sa/4.0/). "
    "Ankesat KPP: Open Contracting Data Registry, publikimi 134, CC BY 4.0.",
    "Ky skedar shpërndahet me licencën CC BY-NC-SA 4.0: përmendni burimin, jo për "
    "qëllime tregtare, shpërndajeni me të njëjtën licencë.",
    DISCLAIMER,
]
EXPORT_LIMIT = 20_000
SINGLE = case((Tender.num_bidders == 1, 1.0), else_=0.0)
IS_HIGH = case((RiskScore.score >= HIGH, 1.0), else_=0.0)
# 1 / 0 for scored tenders, null for unscored ones (left out of the average)
HIGH_OR_NULL = case((RiskScore.score >= HIGH, 1.0), (RiskScore.score.is_not(None), 0.0))
YEAR = func.extract("year", Tender.announced_on)


def _f(v) -> float | None:
    return None if v is None else float(v)


def _r(v, n: int = 4) -> float | None:
    return None if v is None else round(float(v), n)


def _version(db: Session) -> str | None:
    return risk_version(db)


MODEL_LABELS = {
    "v3": "v3 (modeli i aplikacionit)",
    "v2": "v2 (modeli i mëparshëm)",
}
ModelParam = Query(
    None,
    pattern="^(" + "|".join(MODEL_PREFIXES) + ")$",
    description="Risk model for the tender search: v3 or v2 (default: the app's model)",
)


def filters_dep(
    q: str | None = Query(None, max_length=200),
    date_from: date | None = None,
    date_to: date | None = None,
    subsector: list[str] = Query(default=[]),
    flag: list[str] = Query(default=[]),
    level: list[str] = Query(default=[]),
    institution: int | None = None,
    company: int | None = None,
    value_min: float | None = Query(None, ge=0),
    value_max: float | None = Query(None, ge=0),
    sort: str = "score_desc",
) -> TenderFilters:
    f = TenderFilters(
        q=q or None,
        date_from=date_from,
        date_to=date_to,
        subsectors=subsector,
        flags=flag,
        levels=level,
        institution_id=institution,
        company_id=company,
        value_min=value_min,
        value_max=value_max,
        sort=sort,
    )
    problem = f.validate()
    if problem:
        raise HTTPException(422, problem)
    return f


# ------------------------------------------------------------------ meta


@router.get("/risk/meta")
def risk_meta(db: Session = Depends(get_db), _: User = Depends(get_active_user)) -> dict:
    """Indicators, levels and subsectors for the filters, and the model versions shown."""
    version = _version(db)
    graph = latest_graph_run(db)
    return {
        "model_version": version,
        "default_model": app_model(db),
        "models": [
            {"code": m, "label": MODEL_LABELS[m], "version": risk_version(db, m)}
            for m in MODEL_LABELS
        ],
        "graph_version": graph.model_version if graph else None,
        "levels": [
            {"code": c, "label": lbl, "min": lo, "max": hi}
            for (c, lbl, lo), hi in zip(LEVELS, [None, HIGH, MEDIUM], strict=True)
        ],
        "flags": [
            {"code": c, "label": lbl, "group": evidence.FLAG_GROUPS[c]}
            for c, lbl in evidence.flag_labels(version).items()
        ],
        "subsectors": [{"code": c, "name": n} for c, n in SUBSECTOR_NAMES.items()],
        "weights": evidence.weights(version),
        "disclaimer": DISCLAIMER,
    }


# ------------------------------------------------------------------ search


@router.get("/tenders")
def search(
    f: TenderFilters = Depends(filters_dep),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    model: str | None = ModelParam,
    db: Session = Depends(get_db),
    _: User = Depends(get_active_user),
) -> dict:
    model = model or app_model(db)
    version = risk_version(db, model)
    q = base_query(version, f)
    total = db.scalar(select(func.count()).select_from(q.order_by(None).subquery())) or 0
    rows = db.execute(ordered(q, f.sort).limit(page_size).offset((page - 1) * page_size)).all()
    flags = fired_flags(db, version, [r[0].id for r in rows])
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": max(1, -(-total // page_size)),
        "model": model,
        "model_version": version,
        "items": [item(r, flags.get(r[0].id, [])) for r in rows],
    }


def _safe(v) -> str:
    """A CSV cell that a spreadsheet will not run as a formula."""
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


@router.get("/tenders/export.csv")
def export_csv(
    f: TenderFilters = Depends(filters_dep),
    model: str | None = ModelParam,
    db: Session = Depends(get_db),
    _: User = Depends(get_active_user),
) -> Response:
    """Every tender matching the filters (same order as the list), with the data notice."""
    version = risk_version(db, model or app_model(db))
    rows = db.execute(ordered(base_query(version, f), f.sort).limit(EXPORT_LIMIT)).all()
    flags = fired_flags(db, version, [r[0].id for r in rows])
    buf = io.StringIO()
    for line in CSV_NOTICE:
        buf.write(f"# {line}\n")
    buf.write(f"# Modeli i rrezikut: {version or 'pa llogaritur'}\n")
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(
        [
            "kodi",
            "referenca",
            "titulli",
            "data_e_shpalljes",
            "institucioni",
            "fituesi",
            "nipt_fituesi",
            "procedura",
            "nensektori",
            "fondi_limit_leke",
            "oferta_fituese_leke",
            "ofertues",
            "rezultati_0_100",
            "niveli",
            "treguesit",
        ]
    )
    for r in rows:
        d = item(r, flags.get(r[0].id, []))
        w.writerow(
            [
                _safe(d["key"]),
                _safe(d["reference"]),
                _safe(d["title"]),
                d["announced_on"].isoformat() if d["announced_on"] else "",
                _safe((d["institution"] or {}).get("name")),
                _safe((d["winner"] or {}).get("name")),
                _safe((d["winner"] or {}).get("nipt")),
                _safe(d["procedure"]),
                _safe((d["subsector"] or {}).get("name")),
                "" if d["ceiling"] is None else f"{d['ceiling']:.2f}",
                "" if d["value"] is None else f"{d['value']:.2f}",
                "" if d["num_bidders"] is None else d["num_bidders"],
                "" if d["score"] is None else d["score"],
                LEVEL_LABELS.get(d["level"] or "", ""),
                ";".join(d["flags"]),
            ]
        )
    # BOM: spreadsheet programs then read ë and ç correctly.
    body = "﻿" + buf.getvalue()
    return Response(
        content=body.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="hena-tenderet.csv"'},
    )


# ------------------------------------------------------------------ tender detail


def _company_ref(db: Session, cid: int | None) -> dict | None:
    if cid is None:
        return None
    c = db.get(Company, cid)
    return None if c is None else {"id": c.id, "name": c.name, "nipt": c.nipt}


def _rotation_v3(db: Session, tender: Tender, version: str) -> dict:
    """Bid rotation on the tender page when the app runs on v3: graph 1.3's group."""
    found = rotation_groups.groups(db, version, tender_id=tender.id)
    g = found[0] if found else None
    partners = [m for m in (g["members"] if g else []) if m["id"] != tender.winner_company_id]
    return {
        "flag": g is not None,
        "score": g["strength"] if g else None,
        "partner": {"id": partners[0]["id"], "name": partners[0]["name"]} if partners else None,
        "pair": None,
        "group": g,
        "method": "graph-1.3",
    }


def _network(db: Session, tender: Tender, version: str | None = None) -> dict | None:
    run = latest_graph_run(db)
    if run is None:
        return None
    s = db.scalars(
        select(NetworkTenderSignal).where(
            NetworkTenderSignal.tender_id == tender.id,
            NetworkTenderSignal.model_version == run.model_version,
        )
    ).first()
    if s is None:
        return None
    pairs = []
    ids = {int(x) for p in (s.shared_owner_pairs or []) for x in p}
    names = (
        dict(db.execute(select(Company.id, Company.name).where(Company.id.in_(ids))).all())
        if ids
        else {}
    )
    for a, b in s.shared_owner_pairs or []:
        pairs.append(
            [{"id": int(a), "name": names.get(int(a))}, {"id": int(b), "name": names.get(int(b))}]
        )
    pair_row = None
    if (
        not evidence.is_v3(version)
        and s.rotation_flag
        and s.rotation_partner_id
        and tender.winner_company_id
    ):
        lo, hi = sorted((tender.winner_company_id, s.rotation_partner_id))
        r = db.execute(
            _pair_query(run).where(
                NetworkRotationPair.company_a_id == lo,
                NetworkRotationPair.company_b_id == hi,
                NetworkRotationPair.institution_id == tender.institution_id,
                NetworkRotationPair.flagged.is_(True),
            )
        ).first()
        pair_row = _pair(r) if r else None
    inst = (
        db.scalars(
            select(NetworkInstitutionSignal).where(
                NetworkInstitutionSignal.institution_id == tender.institution_id,
                NetworkInstitutionSignal.model_version == run.model_version,
            )
        ).first()
        if tender.institution_id
        else None
    )
    rotation = (
        _rotation_v3(db, tender, version)
        if evidence.is_v3(version)
        else {
            "flag": s.rotation_flag,
            "score": _r(s.rotation_score),
            "partner": _company_ref(db, s.rotation_partner_id),
            "pair": pair_row,
            "group": None,
            "method": "graph-1.2",
        }
    )
    return {
        "model_version": run.model_version,
        "rotation": rotation,
        "shared_owner": {"flag": s.shared_owner_cobid, "pairs": pairs},
        "concentration": {
            "buyer_hhi": _r(s.buyer_hhi),
            "buyer_topk_share": _r(s.buyer_topk_share),
            "top_k": inst.top_k if inst else None,
            "effective_suppliers": _r(inst.effective_suppliers, 2) if inst else None,
            "winner_share_value": _r(s.winner_share_value),
            "winner_share_count": _r(s.winner_share_count),
        },
        "same_community": s.same_community,
        "winner_community": s.winner_community,
        "institution_community": s.institution_community,
    }


def _subsector(db: Session, tender: Tender, rule_code: str | None) -> dict:
    model = db.scalars(
        select(SubsectorLabel)
        .where(
            SubsectorLabel.tender_id == tender.id,
            SubsectorLabel.label_source == LabelSource.model,
        )
        .order_by(SubsectorLabel.created_at.desc(), SubsectorLabel.id.desc())
        .limit(1)
    ).first()
    rules = (
        {"code": rule_code, "name": SUBSECTOR_NAMES.get(rule_code, rule_code)}
        if rule_code
        else None
    )
    clf = (
        {
            "code": model.subsector_code,
            "name": SUBSECTOR_NAMES.get(model.subsector_code, model.subsector_code),
            "confidence": _r(model.confidence),
            "model_version": model.model_version,
        }
        if model
        else None
    )
    return {
        "rules": rules,
        "classifier": clf,
        "agree": None if not (rules and clf) else rules["code"] == clf["code"],
    }


@router.get("/tenders/{tender_id:int}")
def tender_detail(
    tender_id: int, db: Session = Depends(get_db), _: User = Depends(get_active_user)
) -> dict:
    t = db.get(Tender, tender_id)
    if t is None or t.dataset != Dataset.demo:
        raise HTTPException(404, "Tenderi nuk u gjet.")
    version = _version(db)
    inst = db.get(Institution, t.institution_id) if t.institution_id else None
    bids = db.execute(
        select(Bid, Company.name, Company.nipt)
        .join(Company, Company.id == Bid.company_id)
        .where(Bid.tender_id == t.id)
        .order_by(Bid.rank.asc().nulls_last(), Bid.bid_value.asc().nulls_last())
    ).all()
    complainant = aliased(Company)
    appeals = db.execute(
        select(Appeal, complainant.name)
        .outerjoin(complainant, complainant.id == Appeal.complainant_company_id)
        .where(Appeal.tender_id == t.id)
        .order_by(Appeal.filed_on)
    ).all()
    risk = (
        db.scalars(
            select(RiskScore).where(RiskScore.tender_id == t.id, RiskScore.model_version == version)
        ).first()
        if version
        else None
    )
    has_doc = (
        db.scalar(select(TenderDocument.id).where(TenderDocument.tender_id == t.id)) is not None
    )
    n_analyses = db.scalar(
        select(func.count()).select_from(DocumentAnalysis).where(DocumentAnalysis.tender_id == t.id)
    )
    return {
        "tender": {
            "id": t.id,
            "key": t.source_tender_id,
            "reference": t.reference_number,
            "title": t.title,
            "status": t.status,
            "procedure": t.procedure_type_raw,
            "contract_type": t.contract_type,
            "announced_on": t.announced_on,
            "submission_deadline": t.submission_deadline,
            "awarded_on": t.awarded_on,
            "ceiling": _f(t.ceiling_value),
            "value": _f(t.winning_bid),
            # Unrounded: the page rounds it once for display. Rounding here too made
            # 0.99746 show as "99,8%" next to evidence saying 99,7%.
            "bid_ratio": _f(t.winning_bid / t.ceiling_value)
            if t.winning_bid and t.ceiling_value
            else None,
            "num_bidders": t.num_bidders,
            "cpv_code": t.cpv_code,
            "institution": {"id": inst.id, "name": inst.name, "city": inst.city} if inst else None,
            "winner": _company_ref(db, t.winner_company_id),
        },
        "bids": [
            {
                "company": {"id": b.company_id, "name": name, "nipt": nipt},
                "value": _f(b.bid_value),
                "rank": b.rank,
                "is_winner": b.is_winner,
                "is_disqualified": b.is_disqualified,
            }
            for b, name, nipt in bids
        ],
        "appeals": [
            {
                "complaint_number": a.complaint_number,
                "filed_on": a.filed_on,
                "decided_on": a.decided_on,
                "decision_type": a.decision_type,
                "upheld": a.upheld,
                "complainant": {"id": a.complainant_company_id, "name": name}
                if a.complainant_company_id
                else None,
            }
            for a, name in appeals
        ],
        "model": "v3" if evidence.is_v3(version) else "v2",
        "risk": None
        if risk is None
        else {
            "model_version": risk.model_version,
            "score": round(risk.score, 1),
            "level": level(risk.score),
            "rule_component": _r(risk.rule_component),
            "anomaly_component": _r(risk.anomaly_component),
            "reasons": risk.reasons or [],
            "computed_at": risk.computed_at,
        },
        "flags": evidence.tender_flags(db, t, version) if version else [],
        "network": _network(db, t, version),
        "subsector": _subsector(db, t, risk.subsector_code if risk else None),
        "document": {"available": has_doc, "analyses": int(n_analyses or 0)},
        "disclaimer": DISCLAIMER,
    }


# ------------------------------------------------------------------ shared aggregates


def _risk_overview(db: Session, version: str | None, *where) -> dict:
    """Level counts, mean score and the most frequent indicators of a set of tenders."""
    if version is None:
        return {"scored": 0, "avg_score": None, "levels": {}, "flags": []}
    lv = level_case(RiskScore.score)
    rows = db.execute(
        select(lv, func.count(), func.avg(RiskScore.score))
        .select_from(Tender)
        .join(
            RiskScore,
            and_(RiskScore.tender_id == Tender.id, RiskScore.model_version == version),
        )
        .where(Tender.dataset == Dataset.demo, *where)
        .group_by(lv)
    ).all()
    scored = sum(int(n) for _, n, _ in rows)
    total_score = sum(float(a or 0) * int(n) for _, n, a in rows)
    flag_rows = db.execute(
        select(RedFlag.flag_code, func.count())
        .join(Tender, Tender.id == RedFlag.tender_id)
        .where(
            Tender.dataset == Dataset.demo,
            RedFlag.model_version == version,
            RedFlag.triggered.is_(True),
            *where,
        )
        .group_by(RedFlag.flag_code)
    ).all()
    counts = dict(flag_rows)
    flags = [
        {
            "code": c,
            "label": lbl,
            "count": int(counts.get(c, 0)),
            "share": _r(counts.get(c, 0) / scored) if scored else None,
        }
        for c, lbl in evidence.flag_labels(version).items()
    ]
    flags.sort(key=lambda x: -x["count"])
    return {
        "scored": scored,
        "avg_score": round(total_score / scored, 1) if scored else None,
        "levels": {code: int(n) for code, n, _ in rows},
        "flags": flags,
    }


def _by_year(db: Session, version: str | None, *where) -> list[dict]:
    score_join = and_(RiskScore.tender_id == Tender.id, RiskScore.model_version == version)
    rows = db.execute(
        select(
            YEAR,
            func.count(Tender.id),
            func.coalesce(func.sum(VALUE), 0),
            func.avg(RiskScore.score),
            func.avg(SINGLE),
            func.sum(IS_HIGH),
        )
        .select_from(Tender)
        .outerjoin(RiskScore, score_join)
        .where(Tender.dataset == Dataset.demo, Tender.announced_on.is_not(None), *where)
        .group_by(YEAR)
        .order_by(YEAR)
    ).all()
    return [
        {
            "year": int(y),
            "tenders": int(n),
            "value": float(v),
            "avg_score": _r(s, 1),
            "single_bid_share": _r(sb),
            "high": int(h or 0),
        }
        for y, n, v, s, sb, h in rows
    ]


# ------------------------------------------------------------------ company


@router.get("/companies/{company_id:int}")
def company_profile(
    company_id: int, db: Session = Depends(get_db), _: User = Depends(get_active_user)
) -> dict:
    c = db.get(Company, company_id)
    if c is None or c.dataset != Dataset.demo:
        raise HTTPException(404, "Kompania nuk u gjet.")
    version = _version(db)
    won = Tender.winner_company_id == c.id
    wins, value, n_buyers = db.execute(
        select(
            func.count(Tender.id),
            func.coalesce(func.sum(VALUE), 0),
            func.count(Tender.institution_id.distinct()),
        ).where(Tender.dataset == Dataset.demo, won)
    ).one()
    bids = db.scalar(select(func.count()).select_from(Bid).where(Bid.company_id == c.id)) or 0
    run = latest_graph_run(db)
    signals = None
    rotation: list[dict] = []
    if run is not None:
        s = db.scalars(
            select(NetworkCompanySignal).where(
                NetworkCompanySignal.company_id == c.id,
                NetworkCompanySignal.model_version == run.model_version,
            )
        ).first()
        if s is not None:
            signals = {
                "community": s.community,
                "n_co_bidders": s.n_co_bidders,
                "top_buyer_share": _r(s.top_buyer_share),
                "rotation_pairs": s.rotation_pairs,
                "max_rotation_score": _r(s.max_rotation_score),
                "shared_owner_companies": s.shared_owner_companies,
                "shared_owner_cobids": s.shared_owner_cobids,
            }
        rotation = (
            []
            if evidence.is_v3(version)
            else [
                _pair(r)
                for r in db.execute(
                    _pair_query(run)
                    .where(
                        or_(
                            NetworkRotationPair.company_a_id == c.id,
                            NetworkRotationPair.company_b_id == c.id,
                        ),
                        NetworkRotationPair.flagged.is_(True),
                    )
                    .order_by(NetworkRotationPair.score.desc())
                    .limit(10)
                ).all()
            ]
        )
    return {
        "id": c.id,
        "name": c.name,
        "nipt": c.nipt,
        "city": c.city,
        "legal_form": c.legal_form,
        "registered_on": c.registered_on,
        "stats": {
            "wins": int(wins),
            "bids": int(bids),
            "win_rate": _r(wins / bids) if bids else None,
            "total_value": float(value),
            "n_buyers": int(n_buyers),
        },
        "risk": _risk_overview(db, version, won),
        "by_year": _by_year(db, version, won),
        "institutions": _counterparts(db, company_id=c.id),
        "sisters": _shared_owner_with(db, c.id),
        "rotation": rotation,
        "rotation_groups": rotation_groups.groups(db, version, company_id=c.id)
        if evidence.is_v3(version)
        else None,
        "network": signals,
        "model_version": version,
        "graph_version": run.model_version if run else None,
        "disclaimer": DISCLAIMER,
    }


# ------------------------------------------------------------------ institutions

INSTITUTION_SORTS = {
    "avg_score",
    "high_share",
    "single_bid_share",
    "hhi",
    "top1_share",
    "tenders",
    "value",
    "name",
}


def _institution_rows(db: Session, version: str | None, institution_id: int | None = None):
    run = latest_graph_run(db)
    top = aliased(Company)
    score_join = and_(RiskScore.tender_id == Tender.id, RiskScore.model_version == version)
    agg = (
        select(
            Tender.institution_id.label("iid"),
            func.count(Tender.id).label("tenders"),
            func.coalesce(func.sum(VALUE), 0).label("value"),
            func.avg(RiskScore.score).label("avg_score"),
            func.avg(HIGH_OR_NULL).label("high_share"),
            func.avg(SINGLE).label("single_bid_share"),
        )
        .outerjoin(RiskScore, score_join)
        .where(Tender.dataset == Dataset.demo, Tender.institution_id.is_not(None))
        .group_by(Tender.institution_id)
        .subquery()
    )
    sig_join = and_(
        NetworkInstitutionSignal.institution_id == Institution.id,
        NetworkInstitutionSignal.model_version == (run.model_version if run else None),
    )
    q = (
        select(Institution, agg, NetworkInstitutionSignal, top.name.label("top1_name"))
        .join(agg, agg.c.iid == Institution.id)
        .outerjoin(NetworkInstitutionSignal, sig_join)
        .outerjoin(top, top.id == NetworkInstitutionSignal.top1_company_id)
        .where(Institution.dataset == Dataset.demo)
    )
    if institution_id is not None:
        q = q.where(Institution.id == institution_id)
    return db.execute(q).all()


def _institution(row) -> dict:
    i: Institution = row[0]
    s: NetworkInstitutionSignal | None = row.NetworkInstitutionSignal
    return {
        "id": i.id,
        "name": i.name,
        "city": i.city,
        "tenders": int(row.tenders),
        "value": float(row.value),
        "avg_score": _r(row.avg_score, 1),
        "high_share": _r(row.high_share),
        "single_bid_share": _r(row.single_bid_share),
        "hhi": _r(s.hhi) if s else None,
        "top1_share": _r(s.top1_share) if s else None,
        "top1": {"id": s.top1_company_id, "name": row.top1_name}
        if s and s.top1_company_id
        else None,
        "topk_share": _r(s.topk_share) if s else None,
        "top_k": s.top_k if s else None,
        "n_suppliers": s.n_suppliers if s else None,
        "effective_suppliers": _r(s.effective_suppliers, 2) if s else None,
        "rotation_pairs": s.rotation_pairs if s else None,
        "community": s.community if s else None,
    }


@router.get("/institutions")
def institutions(
    sort: str = "avg_score",
    min_tenders: int = Query(1, ge=1),
    jump: bool = False,
    db: Session = Depends(get_db),
    _: User = Depends(get_active_user),
) -> dict:
    """Leaderboard: average risk, share of high-risk and single-bid tenders, concentration,
    and average risk per year. ``jump=true`` keeps institutions with a marked year in the
    last ``trends.RECENT_YEARS`` years of the data (see ``app/explore/trends.py``)."""
    if sort not in INSTITUTION_SORTS:
        raise HTTPException(422, f"Renditje e panjohur: {sort}")
    version = _version(db)
    by_year = trends.yearly(db, version)
    since = trends.recent_from(trends.year_range(db))
    items = []
    for r in _institution_rows(db, version):
        x = _institution(r)
        rows = by_year.get(x["id"], [])
        x["trend"] = trends.sparkline(rows)
        x["recent_jumps"] = trends.recent_jumps(rows, since)
        items.append(x)
    items = [x for x in items if x["tenders"] >= min_tenders]
    if jump:
        items = [x for x in items if x["recent_jumps"]]
    if sort == "name":
        items.sort(key=lambda x: x["name"])
    else:
        items.sort(key=lambda x: (x[sort] is None, -(x[sort] or 0), x["name"]))
    return {
        "model_version": version,
        "sort": sort,
        "recent_from": since,
        "rule": trends.rule(),
        "items": items,
    }


@router.get("/institutions/{institution_id:int}")
def institution_detail(
    institution_id: int, db: Session = Depends(get_db), _: User = Depends(get_active_user)
) -> dict:
    i = db.get(Institution, institution_id)
    if i is None or i.dataset != Dataset.demo:
        raise HTTPException(404, "Institucioni nuk u gjet.")
    version = _version(db)
    rows = _institution_rows(db, version, institution_id)
    base = (
        _institution(rows[0])
        if rows
        else {"id": i.id, "name": i.name, "city": i.city, "tenders": 0, "value": 0.0}
    )
    # Rank among institutions with at least 10 tenders (the concentration indicator's
    # minimum), by average risk.
    board = [
        _institution(r)
        for r in _institution_rows(db, version)
        if int(r.tenders) >= 10 and r.avg_score is not None
    ]
    board.sort(key=lambda x: -(x["avg_score"] or 0))
    rank = next((k + 1 for k, x in enumerate(board) if x["id"] == i.id), None)
    run = latest_graph_run(db)
    rotation = (
        [
            _pair(r)
            for r in db.execute(
                _pair_query(run)
                .where(
                    NetworkRotationPair.institution_id == i.id,
                    NetworkRotationPair.flagged.is_(True),
                )
                .order_by(NetworkRotationPair.score.desc())
                .limit(10)
            ).all()
        ]
        if run and not evidence.is_v3(version)
        else []
    )
    mine = Tender.institution_id == i.id
    appeals_total, appeals_upheld = db.execute(
        select(
            func.count(Appeal.id),
            func.coalesce(func.sum(case((Appeal.upheld.is_(True), 1), else_=0)), 0),
        ).where(Appeal.institution_id == i.id)
    ).one()
    return {
        **base,
        "rank": rank,
        "ranked": len(board),
        "risk": _risk_overview(db, version, mine),
        "by_year": _by_year(db, version, mine),
        "suppliers": _counterparts(db, institution_id=i.id),
        "rotation": rotation,
        "rotation_groups": rotation_groups.groups(db, version, institution_id=i.id)
        if evidence.is_v3(version)
        else None,
        "appeals": {"total": int(appeals_total), "upheld": int(appeals_upheld)},
        "model_version": version,
        "graph_version": run.model_version if run else None,
        "disclaimer": DISCLAIMER,
    }


@router.get("/institutions/{institution_id:int}/trends")
def institution_trends(
    institution_id: int, db: Session = Depends(get_db), _: User = Depends(get_active_user)
) -> dict:
    """ "Si ka ndryshuar": four metrics per year and the years that stand out against the
    institution's own earlier years. Computed on request, nothing stored."""
    i = db.get(Institution, institution_id)
    if i is None or i.dataset != Dataset.demo:
        raise HTTPException(404, "Institucioni nuk u gjet.")
    version = _version(db)
    years = trends.year_range(db)
    rows = trends.yearly(db, version, i.id).get(i.id, [])
    since = trends.recent_from(years)
    return {
        "id": i.id,
        "name": i.name,
        "years": trends.detail_rows(db, rows),
        "recent_from": since,
        "recent_jumps": trends.recent_jumps(rows, since),
        "rule": trends.rule(),
        "model_version": version,
        "disclaimer": DISCLAIMER,
    }


# ------------------------------------------------------------------ dashboard


@router.get("/stats/dashboard")
def dashboard(db: Session = Depends(get_db), _: User = Depends(get_active_user)) -> dict:
    """Summary charts: tenders and risk by year, indicators, subsectors, top lists."""
    version = _version(db)
    risk = _risk_overview(db, version)
    any_flag = (
        db.scalar(
            select(func.count(RedFlag.tender_id.distinct())).where(
                RedFlag.model_version == version, RedFlag.triggered.is_(True)
            )
        )
        if version
        else 0
    )
    score_join = and_(RiskScore.tender_id == Tender.id, RiskScore.model_version == version)
    subs = db.execute(
        select(
            RiskScore.subsector_code,
            func.count(Tender.id),
            func.coalesce(func.sum(VALUE), 0),
            func.avg(SINGLE),
        )
        .select_from(Tender)
        .join(RiskScore, score_join)
        .where(Tender.dataset == Dataset.demo)
        .group_by(RiskScore.subsector_code)
    ).all()
    top = (
        db.execute(
            base_query(version, TenderFilters())
            .order_by(RiskScore.score.desc().nulls_last(), Tender.source_tender_id)
            .limit(5)
        ).all()
        if version
        else []
    )
    top_flags = fired_flags(db, version, [r[0].id for r in top])
    board = [
        _institution(r)
        for r in _institution_rows(db, version)
        if int(r.tenders) >= 10 and r.avg_score is not None
    ]
    board.sort(key=lambda x: (-(x["avg_score"] or 0), x["name"]))
    return {
        "model_version": version,
        "scored": risk["scored"],
        "with_flag": int(any_flag or 0),
        "levels": risk["levels"],
        "flags": risk["flags"],
        "by_year": _by_year(db, version),
        "subsectors": sorted(
            (
                {
                    "code": code,
                    "name": SUBSECTOR_NAMES.get(code, code),
                    "tenders": int(n),
                    "value": float(v),
                    "single_bid_share": _r(sb),
                }
                for code, n, v, sb in subs
            ),
            key=lambda x: -x["tenders"],
        ),
        "top_tenders": [item(r, top_flags.get(r[0].id, [])) for r in top],
        "top_institutions": board[:5],
        "disclaimer": DISCLAIMER,
    }

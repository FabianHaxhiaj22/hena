"""Company graph API: the buyer–supplier network and its network signals.

All endpoints need a logged-in user and read the latest graph run of the synthetic
dataset (``python -m app.graph.run``). Possible bid rotation follows the app's risk model:
with v3 (the default when stored) it is graph 1.3's turn-taking groups, read from v3's
stored flags (``/rotation-groups``); with v2 it is graph 1.2's pairs (``/rotation``).
Results are risk indicators, not proof.
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.db import get_db
from app.deps import get_active_user
from app.explore import rotation as rotation_groups
from app.explore.levels import app_model, risk_version
from app.models import (
    Bid,
    Company,
    CompanyOwnerLink,
    Dataset,
    Institution,
    NetworkCompanySignal,
    NetworkInstitutionSignal,
    NetworkRotationPair,
    NetworkRun,
    NetworkTenderSignal,
    Subsector,
    Tender,
    User,
)

router = APIRouter(prefix="/api/network", tags=["network"])

DATASET = Dataset.demo
NO_RUN = "Rrjeti nuk është llogaritur ende."
OWNER_NOTE = (
    "Të dhënat sintetike nuk kanë informacion për pronarët e kompanive, "
    "prandaj nuk tregohet asnjë lidhje 'pronar i përbashkët'."
)


def latest_run(db: Session) -> NetworkRun | None:
    return db.scalars(
        select(NetworkRun)
        .where(NetworkRun.dataset == DATASET)
        .order_by(NetworkRun.computed_at.desc(), NetworkRun.id.desc())
        .limit(1)
    ).first()


def require_run(db: Session = Depends(get_db), _: User = Depends(get_active_user)) -> NetworkRun:
    run = latest_run(db)
    if run is None:
        raise HTTPException(404, NO_RUN)
    return run


def _owner(run: NetworkRun) -> dict:
    links = int((run.stats or {}).get("owner_links", 0))
    return {"available": links > 0, "links": links, "note": None if links else OWNER_NOTE}


def _round(v: float | None, n: int = 4) -> float | None:
    return None if v is None else round(v, n)


def _sister_pairs(db: Session, company_id: int | None = None) -> list[tuple[int, int]]:
    """Pairs (a, b), a < b, of synthetic companies with at least one owner in common.

    Only the pairs leave this function: the owner keys themselves are never returned.
    """
    la, lb = aliased(CompanyOwnerLink), aliased(CompanyOwnerLink)
    q = (
        select(la.company_id, lb.company_id)
        .join(lb, and_(lb.owner_key == la.owner_key, lb.company_id > la.company_id))
        .join(Company, Company.id == la.company_id)
        .where(Company.dataset == DATASET)
        .distinct()
    )
    if company_id is not None:
        q = q.where(or_(la.company_id == company_id, lb.company_id == company_id))
    return sorted((int(a), int(b)) for a, b in db.execute(q).all())


def _shared_owner_with(db: Session, company_id: int) -> list[dict]:
    """Sister companies of one company, with the tenders where both bid."""
    others = [b if a == company_id else a for a, b in _sister_pairs(db, company_id)]
    if not others:
        return []
    mine = select(Bid.tender_id).where(Bid.company_id == company_id)
    rows = db.execute(
        select(Company.id, Company.name, func.count(Bid.tender_id.distinct()))
        .outerjoin(Bid, and_(Bid.company_id == Company.id, Bid.tender_id.in_(mine)))
        .where(Company.id.in_(others))
        .group_by(Company.id, Company.name)
        .order_by(Company.name)
    ).all()
    return [{"id": i, "name": name, "cobids": int(n)} for i, name, n in rows]


@router.get("/summary")
def summary(db: Session = Depends(get_db), _: User = Depends(get_active_user)) -> dict:
    run = latest_run(db)
    if run is None:
        return {"computed": False, "model_version": None, "stats": None, "owner_data": None}
    return {
        "computed": True,
        "model_version": run.model_version,
        "computed_at": run.computed_at,
        "stats": run.stats,
        "config": run.config,
        "owner_data": _owner(run),
    }


@router.get("/graph")
def graph(db: Session = Depends(get_db), run: NetworkRun = Depends(require_run)) -> dict:
    """Every node with its community and position, every win edge, and the communities."""
    v = run.model_version
    nodes = []
    inst_rows = db.execute(
        select(NetworkInstitutionSignal, Institution.name)
        .join(Institution, Institution.id == NetworkInstitutionSignal.institution_id)
        .where(NetworkInstitutionSignal.model_version == v)
        .order_by(NetworkInstitutionSignal.institution_id)
    ).all()
    for s, name in inst_rows:
        nodes.append(
            {
                "id": f"i:{s.institution_id}",
                "kind": "institution",
                "entity_id": s.institution_id,
                "name": name,
                "community": s.community,
                "x": _round(s.layout_x),
                "y": _round(s.layout_y),
                "wins": s.n_tenders,
                "value": s.total_value,
                "rotation_pairs": s.rotation_pairs,
            }
        )
    comp_rows = db.execute(
        select(NetworkCompanySignal, Company.name)
        .join(Company, Company.id == NetworkCompanySignal.company_id)
        .where(NetworkCompanySignal.model_version == v, NetworkCompanySignal.community.is_not(None))
        .order_by(NetworkCompanySignal.company_id)
    ).all()
    for s, name in comp_rows:
        nodes.append(
            {
                "id": f"c:{s.company_id}",
                "kind": "company",
                "entity_id": s.company_id,
                "name": name,
                "community": s.community,
                "x": _round(s.layout_x),
                "y": _round(s.layout_y),
                "wins": s.wins,
                "value": s.total_value,
                "rotation_pairs": s.rotation_pairs,
            }
        )

    erows = db.execute(
        select(
            Tender.institution_id,
            Tender.winner_company_id,
            func.count(Tender.id),
            func.coalesce(func.sum(Tender.winning_bid), 0),
        )
        .where(
            Tender.dataset == DATASET,
            Tender.institution_id.is_not(None),
            Tender.winner_company_id.is_not(None),
        )
        .group_by(Tender.institution_id, Tender.winner_company_id)
        .order_by(Tender.institution_id, Tender.winner_company_id)
    ).all()
    edges = [
        {"source": f"i:{i}", "target": f"c:{c}", "wins": int(n), "value": float(val)}
        for i, c, n, val in erows
    ]

    community_of = {n["id"]: n["community"] for n in nodes}
    comms: dict[int, dict] = {}
    for n in nodes:
        c = comms.setdefault(
            n["community"],
            {
                "id": n["community"],
                "institutions": 0,
                "companies": 0,
                "internal_wins": 0,
                "internal_value": 0.0,
                "rotation_pairs": 0,
            },
        )
        c["institutions" if n["kind"] == "institution" else "companies"] += 1
        if n["kind"] == "institution":
            c["rotation_pairs"] += n["rotation_pairs"]
    total_wins = sum(e["wins"] for e in edges) or 1
    for e in edges:
        k = community_of.get(e["source"])
        if k is not None and k == community_of.get(e["target"]):
            comms[k]["internal_wins"] += e["wins"]
            comms[k]["internal_value"] += e["value"]
    communities = sorted(comms.values(), key=lambda c: c["id"])
    for c in communities:
        c["size"] = c["institutions"] + c["companies"]
        c["share_of_wins"] = round(c["internal_wins"] / total_wins, 4)
    owner_edges = [
        {"source": f"c:{a}", "target": f"c:{b}"}
        for a, b in _sister_pairs(db)
        if f"c:{a}" in community_of and f"c:{b}" in community_of
    ]
    return {
        "model_version": v,
        "nodes": nodes,
        "edges": edges,
        "owner_edges": owner_edges,
        "communities": communities,
        "owner_data": _owner(run),
    }


def _pair_query(run: NetworkRun):
    a, b = aliased(Company), aliased(Company)
    return (
        select(
            NetworkRotationPair,
            a.name.label("a_name"),
            b.name.label("b_name"),
            Institution.name.label("institution_name"),
            Subsector.name_sq.label("subsector_name"),
        )
        .join(a, a.id == NetworkRotationPair.company_a_id)
        .join(b, b.id == NetworkRotationPair.company_b_id)
        .join(Institution, Institution.id == NetworkRotationPair.institution_id)
        .join(Subsector, Subsector.code == NetworkRotationPair.subsector_code)
        .where(NetworkRotationPair.model_version == run.model_version)
    )


def _pair(row) -> dict:
    p = row[0]
    return {
        "id": p.id,
        "company_a": {"id": p.company_a_id, "name": row.a_name},
        "company_b": {"id": p.company_b_id, "name": row.b_name},
        "institution": {"id": p.institution_id, "name": row.institution_name},
        "subsector": {"code": p.subsector_code, "name": row.subsector_name},
        "cell_tenders": p.cell_tenders,
        "wins_a": p.wins_a,
        "wins_b": p.wins_b,
        "bids_a": p.bids_a,
        "bids_b": p.bids_b,
        "co_bids_cell": p.co_bids_cell,
        "co_bids_market": p.co_bids_market,
        "contested_bids": p.contested_bids,
        "cover_bids": p.cover_bids,
        "alternation": _round(p.alternation),
        "p_no_meeting": _round(p.p_no_meeting, 6),
        "p_chance": _round(p.p_chance, 6),
        "joint_share": _round(p.joint_share),
        "score": _round(p.score),
        "flagged": p.flagged,
    }


@router.get("/rotation")
def rotation(
    flagged_only: bool = True,
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
    run: NetworkRun = Depends(require_run),
) -> list[dict]:
    """Candidate bid-rotation pairs: flagged ones first, then the nearest misses
    (fewest failed criteria), each group by score."""
    t = ((run.config or {}).get("rotation")) or {}
    failed = (
        case((NetworkRotationPair.contested_bids > t.get("max_contested_bids", 0), 1), else_=0)
        + case((NetworkRotationPair.alternation < t.get("min_alternation", 0.5), 1), else_=0)
        + case((NetworkRotationPair.p_chance > t.get("max_p_chance", 0.25), 1), else_=0)
    )
    q = _pair_query(run)
    if flagged_only:
        q = q.where(NetworkRotationPair.flagged.is_(True))
    q = q.order_by(
        NetworkRotationPair.flagged.desc(),
        failed,
        NetworkRotationPair.score.desc(),
        NetworkRotationPair.id,
    ).limit(limit)
    return [_pair(r) for r in db.execute(q).all()]


def _groups(db: Session, **where) -> list[dict] | None:
    """v3's turn-taking groups when the app runs on v3, else None (graph 1.2 pairs apply)."""
    if app_model(db) != "v3":
        return None
    return rotation_groups.groups(db, risk_version(db, "v3"), **where)


@router.get("/rotation-groups")
def rotation_group_list(db: Session = Depends(get_db), _: User = Depends(get_active_user)) -> dict:
    """Possible bid rotation as the app's model judges it: with v3, graph 1.3's groups that
    take turns at one buyer (read from v3's stored ``bid_rotation`` flags)."""
    model = app_model(db)
    return {
        "model": model,
        "model_version": risk_version(db, model),
        "method": "graph-1.3" if model == "v3" else "graph-1.2",
        "groups": _groups(db) or [],
    }


@router.get("/concentration")
def concentration(
    limit: int = Query(20, ge=1, le=500),
    min_tenders: int = Query(5, ge=1),
    db: Session = Depends(get_db),
    run: NetworkRun = Depends(require_run),
) -> list[dict]:
    """Institutions whose spending is most concentrated on few suppliers (by HHI)."""
    top = aliased(Company)
    rows = db.execute(
        select(NetworkInstitutionSignal, Institution.name, top.name)
        .join(Institution, Institution.id == NetworkInstitutionSignal.institution_id)
        .outerjoin(top, top.id == NetworkInstitutionSignal.top1_company_id)
        .where(
            NetworkInstitutionSignal.model_version == run.model_version,
            NetworkInstitutionSignal.n_tenders >= min_tenders,
        )
        .order_by(NetworkInstitutionSignal.hhi.desc(), NetworkInstitutionSignal.institution_id)
        .limit(limit)
    ).all()
    return [
        {
            "institution": {"id": s.institution_id, "name": name},
            "community": s.community,
            "n_tenders": s.n_tenders,
            "total_value": s.total_value,
            "n_suppliers": s.n_suppliers,
            "top1": {"id": s.top1_company_id, "name": top_name, "share": _round(s.top1_share)},
            "top_k": s.top_k,
            "topk_share": _round(s.topk_share),
            "hhi": _round(s.hhi),
            "effective_suppliers": _round(s.effective_suppliers, 2),
        }
        for s, name, top_name in rows
    ]


def _counterparts(db: Session, *, company_id: int | None = None, institution_id: int | None = None):
    """Top win partners: buyers of a company, or suppliers of an institution."""
    buyer_total = (
        select(Tender.institution_id, func.sum(Tender.winning_bid).label("total"))
        .where(Tender.dataset == DATASET)
        .group_by(Tender.institution_id)
        .subquery()
    )
    if company_id is not None:
        q = (
            select(
                Institution.id,
                Institution.name,
                func.count(Tender.id),
                func.coalesce(func.sum(Tender.winning_bid), 0),
                buyer_total.c.total,
            )
            .join(Institution, Institution.id == Tender.institution_id)
            .join(buyer_total, buyer_total.c.institution_id == Tender.institution_id)
            .where(Tender.dataset == DATASET, Tender.winner_company_id == company_id)
            .group_by(Institution.id, Institution.name, buyer_total.c.total)
        )
    else:
        q = (
            select(
                Company.id,
                Company.name,
                func.count(Tender.id),
                func.coalesce(func.sum(Tender.winning_bid), 0),
                buyer_total.c.total,
            )
            .join(Company, Company.id == Tender.winner_company_id)
            .join(buyer_total, buyer_total.c.institution_id == Tender.institution_id)
            .where(Tender.dataset == DATASET, Tender.institution_id == institution_id)
            .group_by(Company.id, Company.name, buyer_total.c.total)
        )
    rows = db.execute(q.order_by(func.sum(Tender.winning_bid).desc()).limit(10)).all()
    return [
        {
            "id": i,
            "name": name,
            "wins": int(n),
            "value": float(val),
            # share of the buyer's total spending
            "share": _round(float(val) / float(tot)) if tot else None,
        }
        for i, name, n, val, tot in rows
    ]


@router.get("/companies/{company_id}")
def company_detail(
    company_id: int, db: Session = Depends(get_db), run: NetworkRun = Depends(require_run)
) -> dict:
    row = db.execute(
        select(Company, NetworkCompanySignal)
        .outerjoin(
            NetworkCompanySignal,
            and_(
                NetworkCompanySignal.company_id == Company.id,
                NetworkCompanySignal.model_version == run.model_version,
            ),
        )
        .where(Company.id == company_id, Company.dataset == DATASET)
    ).first()
    if row is None:
        raise HTTPException(404, "Kompania nuk u gjet.")
    c, s = row
    pairs = db.execute(
        _pair_query(run)
        .where(
            or_(
                NetworkRotationPair.company_a_id == company_id,
                NetworkRotationPair.company_b_id == company_id,
            )
        )
        .order_by(NetworkRotationPair.flagged.desc(), NetworkRotationPair.score.desc())
        .limit(10)
    ).all()
    return {
        "kind": "company",
        "id": c.id,
        "name": c.name,
        "nipt": c.nipt,
        "signals": None
        if s is None
        else {
            "community": s.community,
            "n_buyers": s.n_buyers,
            "wins": s.wins,
            "bids": s.bids,
            "win_rate": _round(s.wins / s.bids) if s.bids else None,
            "total_value": s.total_value,
            "top_buyer_share": _round(s.top_buyer_share),
            "n_co_bidders": s.n_co_bidders,
            "rotation_pairs": s.rotation_pairs,
            "max_rotation_score": _round(s.max_rotation_score),
            "shared_owner_companies": s.shared_owner_companies,
            "shared_owner_cobids": s.shared_owner_cobids,
        },
        "buyers": _counterparts(db, company_id=company_id),
        "shared_owner_with": _shared_owner_with(db, company_id),
        "rotation": [_pair(r) for r in pairs],
        "rotation_groups": _groups(db, company_id=company_id),
        "owner_data": _owner(run),
        "model_version": run.model_version,
    }


@router.get("/institutions/{institution_id}")
def institution_detail(
    institution_id: int, db: Session = Depends(get_db), run: NetworkRun = Depends(require_run)
) -> dict:
    row = db.execute(
        select(Institution, NetworkInstitutionSignal)
        .outerjoin(
            NetworkInstitutionSignal,
            and_(
                NetworkInstitutionSignal.institution_id == Institution.id,
                NetworkInstitutionSignal.model_version == run.model_version,
            ),
        )
        .where(Institution.id == institution_id, Institution.dataset == DATASET)
    ).first()
    if row is None:
        raise HTTPException(404, "Institucioni nuk u gjet.")
    i, s = row
    pairs = db.execute(
        _pair_query(run)
        .where(
            NetworkRotationPair.institution_id == institution_id,
            NetworkRotationPair.flagged.is_(True),
        )
        .order_by(NetworkRotationPair.score.desc())
        .limit(10)
    ).all()
    return {
        "kind": "institution",
        "id": i.id,
        "name": i.name,
        "city": i.city,
        "signals": None
        if s is None
        else {
            "community": s.community,
            "n_tenders": s.n_tenders,
            "total_value": s.total_value,
            "n_suppliers": s.n_suppliers,
            "top1_share": _round(s.top1_share),
            "top_k": s.top_k,
            "topk_share": _round(s.topk_share),
            "hhi": _round(s.hhi),
            "effective_suppliers": _round(s.effective_suppliers, 2),
            "top1_share_count": _round(s.top1_share_count),
            "rotation_pairs": s.rotation_pairs,
        },
        "suppliers": _counterparts(db, institution_id=institution_id),
        "rotation": [_pair(r) for r in pairs],
        "rotation_groups": _groups(db, institution_id=institution_id),
        "model_version": run.model_version,
    }


@router.get("/tenders/{tender_id}")
def tender_signals(
    tender_id: int, db: Session = Depends(get_db), run: NetworkRun = Depends(require_run)
) -> dict:
    s = db.scalars(
        select(NetworkTenderSignal)
        .join(Tender, Tender.id == NetworkTenderSignal.tender_id)
        .where(
            NetworkTenderSignal.tender_id == tender_id,
            NetworkTenderSignal.model_version == run.model_version,
            Tender.dataset == DATASET,
        )
    ).first()
    if s is None:
        raise HTTPException(404, "Tenderi nuk u gjet.")
    return {
        "tender_id": s.tender_id,
        "winner_community": s.winner_community,
        "institution_community": s.institution_community,
        "same_community": s.same_community,
        "winner_share_value": _round(s.winner_share_value),
        "winner_share_count": _round(s.winner_share_count),
        "buyer_topk_share": _round(s.buyer_topk_share),
        "buyer_hhi": _round(s.buyer_hhi),
        "shared_owner_cobid": s.shared_owner_cobid,
        "shared_owner_pairs": s.shared_owner_pairs,
        "rotation_flag": s.rotation_flag,
        "rotation_score": _round(s.rotation_score),
        "rotation_partner_id": s.rotation_partner_id,
        "evidence": s.evidence,
        "model_version": run.model_version,
    }

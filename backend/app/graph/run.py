"""Run the company graph on the synthetic data in the database and store the signals.

    python -m app.graph.run

Writes (replacing the previous graph run):
* network_runs                 version, configuration, summary numbers
* network_institution_signals  community, supplier concentration, layout
* network_company_signals      community, reach, buyer dependence, rotation evidence,
                               sister companies (shared owner)
* network_tender_signals       network context of every tender, incl. sister companies
                               bidding in it
* network_rotation_pairs       candidate pairs with the rotation check (flagged or not)

Reads tenders, bids, companies and company_owner_links only. The v1 risk tables
(red_flags, risk_scores, subsector_labels) are neither read nor written: the subsector
comes from the same keyword rules (app.risk.subsector.classify), computed here.
"""

import pandas as pd
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db import session_factory
from app.graph.config import GraphConfig
from app.graph.signals import GraphResult, analyse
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
    Tender,
)
from app.risk.subsector import classify

DATASET = Dataset.demo  # the synthetic dataset


def load_owners(db: Session) -> pd.DataFrame:
    """Owner links of the synthetic companies (company_id, owner_key)."""
    rows = db.execute(
        select(CompanyOwnerLink.company_id, CompanyOwnerLink.owner_key)
        .join(Company, Company.id == CompanyOwnerLink.company_id)
        .where(Company.dataset == DATASET)
    ).all()
    return pd.DataFrame(rows, columns=["company_id", "owner_key"])


def load_frames(db: Session) -> tuple[pd.DataFrame, pd.DataFrame, list[int]]:
    rows = db.execute(
        select(
            Tender.id,
            Tender.institution_id,
            Tender.winner_company_id,
            Tender.winning_bid,
            Tender.title,
            Tender.cpv_code,
            Tender.announced_on,
        ).where(Tender.dataset == DATASET)
    ).all()
    tenders = pd.DataFrame(
        rows,
        columns=[
            "tender_id",
            "institution_id",
            "winner_id",
            "value",
            "title",
            "cpv",
            "announced_on",
        ],
    )
    tenders["value"] = pd.to_numeric(tenders["value"], errors="coerce").astype(float)
    tenders["subsector"] = [
        classify(t, c)[0] for t, c in zip(tenders["title"], tenders["cpv"], strict=True)
    ]
    tenders = tenders.drop(columns=["title", "cpv"])

    brows = db.execute(
        select(Bid.tender_id, Bid.company_id)
        .join(Tender, Tender.id == Bid.tender_id)
        .where(Tender.dataset == DATASET)
    ).all()
    bids = pd.DataFrame(brows, columns=["tender_id", "company_id"])
    company_ids = list(db.scalars(select(Company.id).where(Company.dataset == DATASET)))
    return tenders, bids, company_ids


def owner_links_available(db: Session) -> int:
    """Number of shared-owner links for the synthetic companies (0 in this dataset)."""
    return (
        db.scalar(
            select(func.count())
            .select_from(CompanyOwnerLink)
            .join(Company, Company.id == CompanyOwnerLink.company_id)
            .where(Company.dataset == DATASET)
        )
        or 0
    )


def _f(v) -> float | None:
    return None if v is None or pd.isna(v) else float(v)


def _i(v) -> int | None:
    return None if v is None or pd.isna(v) else int(v)


def clear(db: Session) -> None:
    """Remove the stored graph results of the synthetic dataset."""
    tenders = select(Tender.id).where(Tender.dataset == DATASET)
    companies = select(Company.id).where(Company.dataset == DATASET)
    institutions = select(Institution.id).where(Institution.dataset == DATASET)
    db.execute(delete(NetworkTenderSignal).where(NetworkTenderSignal.tender_id.in_(tenders)))
    db.execute(delete(NetworkCompanySignal).where(NetworkCompanySignal.company_id.in_(companies)))
    db.execute(
        delete(NetworkInstitutionSignal).where(
            NetworkInstitutionSignal.institution_id.in_(institutions)
        )
    )
    db.execute(
        delete(NetworkRotationPair).where(NetworkRotationPair.institution_id.in_(institutions))
    )
    db.execute(delete(NetworkRun).where(NetworkRun.dataset == DATASET))


def store(db: Session, res: GraphResult, cfg: GraphConfig, stats: dict) -> None:
    version = cfg.version
    clear(db)
    db.add(NetworkRun(dataset=DATASET, model_version=version, config=cfg.as_dict(), stats=stats))
    for r in res.institutions.itertuples(index=False):
        db.add(
            NetworkInstitutionSignal(
                institution_id=int(r.institution_id),
                community=_i(r.community),
                n_tenders=int(r.n_tenders),
                total_value=float(r.total_value),
                n_suppliers=int(r.n_suppliers),
                top1_company_id=_i(r.top1_company_id),
                top1_share=_f(r.top1_share),
                top_k=int(r.top_k),
                topk_share=_f(r.topk_share),
                hhi=_f(r.hhi),
                effective_suppliers=_f(r.effective_suppliers),
                top1_share_count=_f(r.top1_share_count),
                rotation_pairs=int(r.rotation_pairs),
                layout_x=_f(r.layout_x),
                layout_y=_f(r.layout_y),
                model_version=version,
            )
        )
    for r in res.companies.itertuples(index=False):
        db.add(
            NetworkCompanySignal(
                company_id=int(r.company_id),
                community=_i(r.community),
                n_buyers=int(r.n_buyers),
                wins=int(r.wins),
                bids=int(r.bids),
                total_value=float(r.total_value),
                top_buyer_share=_f(r.top_buyer_share),
                n_co_bidders=int(r.n_co_bidders),
                rotation_pairs=int(r.rotation_pairs),
                max_rotation_score=_f(r.max_rotation_score),
                shared_owner_companies=int(r.shared_owner_companies),
                shared_owner_cobids=int(r.shared_owner_cobids),
                layout_x=_f(r.layout_x),
                layout_y=_f(r.layout_y),
                model_version=version,
            )
        )
    for r in res.tenders.itertuples(index=False):
        db.add(
            NetworkTenderSignal(
                tender_id=int(r.tender_id),
                winner_community=_i(r.winner_community),
                institution_community=_i(r.institution_community),
                same_community=None if r.same_community is None else bool(r.same_community),
                winner_share_value=_f(r.winner_share_value),
                winner_share_count=_f(r.winner_share_count),
                buyer_topk_share=_f(r.buyer_topk_share),
                buyer_hhi=_f(r.buyer_hhi),
                shared_owner_cobid=bool(r.shared_owner_cobid),
                shared_owner_pairs=r.shared_owner_pairs,
                rotation_flag=bool(r.rotation_flag),
                rotation_score=_f(r.rotation_score),
                rotation_partner_id=_i(r.rotation_partner_id),
                evidence=r.evidence,
                model_version=version,
            )
        )
    for r in res.pairs.itertuples(index=False):
        db.add(
            NetworkRotationPair(
                company_a_id=int(r.company_a_id),
                company_b_id=int(r.company_b_id),
                institution_id=int(r.institution_id),
                subsector_code=r.subsector,
                cell_tenders=int(r.cell_tenders),
                wins_a=int(r.wins_a),
                wins_b=int(r.wins_b),
                bids_a=int(r.bids_a),
                bids_b=int(r.bids_b),
                co_bids_cell=int(r.co_bids_cell),
                co_bids_market=int(r.co_bids_market),
                contested_bids=int(r.contested_bids),
                cover_bids=int(r.cover_bids),
                alternation=float(r.alternation),
                p_no_meeting=float(r.p_no_meeting),
                p_chance=float(r.p_chance),
                joint_share=float(r.joint_share),
                score=float(r.score),
                flagged=bool(r.flagged),
                tender_ids=list(r.tender_ids),
                model_version=version,
            )
        )
    db.commit()


def run(db: Session, cfg: GraphConfig | None = None) -> GraphResult:
    cfg = cfg or GraphConfig()
    tenders, bids, company_ids = load_frames(db)
    if tenders.empty:
        raise SystemExit("No synthetic tenders in the database. Load them first.")
    res = analyse(tenders, bids, cfg, company_ids, load_owners(db))
    stats = {**res.stats, "owner_links": owner_links_available(db)}
    res.stats = stats
    store(db, res, cfg, stats)
    return res


def main() -> None:
    cfg = GraphConfig()
    with session_factory()() as db:
        res = run(db, cfg)
    print(f"graph {cfg.version}:", res.stats)
    if res.stats["owner_links"] == 0:
        print("note: the synthetic data has no shared-owner information (company_owner_links)")


if __name__ == "__main__":
    main()

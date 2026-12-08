"""Tender search: the filters of the Tenderët page, shared by the list and the CSV export.

Sorted by the score of the frozen model asked for (the app's model, v3 when stored, unless
``model=v2``), highest first, unless another order is asked for. A
tender without a score from that model (it has not run) sorts last.
"""

from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.explore.evidence import FLAG_LABELS
from app.explore.levels import LEVEL_LABELS, level, levels_condition
from app.models import (
    SUBSECTORS,
    Company,
    Dataset,
    Institution,
    RedFlag,
    RiskScore,
    Tender,
)

SUBSECTOR_NAMES = dict(SUBSECTORS)

SORTS = {
    "score_desc",
    "score_asc",
    "date_desc",
    "date_asc",
    "value_desc",
    "value_asc",
}

# The value of a tender: its winning bid (every synthetic tender has one), else its
# fondi limit.
VALUE = func.coalesce(Tender.winning_bid, Tender.ceiling_value)


@dataclass
class TenderFilters:
    q: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    subsectors: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    levels: list[str] = field(default_factory=list)
    institution_id: int | None = None
    company_id: int | None = None
    value_min: float | None = None
    value_max: float | None = None
    sort: str = "score_desc"

    def validate(self) -> str | None:
        """An error message for an unknown code, else None."""
        bad = [s for s in self.subsectors if s not in SUBSECTOR_NAMES]
        if bad:
            return f"Nënsektor i panjohur: {', '.join(bad)}"
        bad = [f for f in self.flags if f not in FLAG_LABELS]
        if bad:
            return f"Tregues i panjohur: {', '.join(bad)}"
        bad = [lv for lv in self.levels if lv not in LEVEL_LABELS]
        if bad:
            return f"Nivel i panjohur: {', '.join(bad)}"
        if self.sort not in SORTS:
            return f"Renditje e panjohur: {self.sort}"
        return None


def base_query(version: str | None, f: TenderFilters) -> Select:
    """Tender, institution name, winner name and the risk score of ``version``, filtered."""
    winner = aliased(Company)
    score_join = and_(RiskScore.tender_id == Tender.id, RiskScore.model_version == version)
    q = (
        select(
            Tender,
            Institution.name.label("institution_name"),
            winner.name.label("winner_name"),
            winner.nipt.label("winner_nipt"),
            RiskScore.score.label("score"),
            RiskScore.subsector_code.label("subsector_code"),
        )
        .outerjoin(Institution, Institution.id == Tender.institution_id)
        .outerjoin(winner, winner.id == Tender.winner_company_id)
        .outerjoin(RiskScore, score_join)
        .where(Tender.dataset == Dataset.demo)
    )
    if f.q:
        like = f"%{f.q.strip().lower()}%"
        q = q.where(
            or_(
                func.lower(Tender.title).like(like),
                func.lower(Tender.source_tender_id).like(like),
                func.lower(Tender.reference_number).like(like),
            )
        )
    if f.date_from:
        q = q.where(Tender.announced_on >= f.date_from)
    if f.date_to:
        q = q.where(Tender.announced_on <= f.date_to)
    if f.subsectors:
        q = q.where(RiskScore.subsector_code.in_(f.subsectors))
    if f.levels:
        q = q.where(levels_condition(RiskScore.score, f.levels))
    if f.institution_id is not None:
        q = q.where(Tender.institution_id == f.institution_id)
    if f.company_id is not None:
        q = q.where(Tender.winner_company_id == f.company_id)
    if f.value_min is not None:
        q = q.where(f.value_min <= VALUE)
    if f.value_max is not None:
        q = q.where(f.value_max >= VALUE)
    # Every selected indicator must have fired on the tender (AND).
    for code in f.flags:
        q = q.where(
            Tender.id.in_(
                select(RedFlag.tender_id).where(
                    RedFlag.flag_code == code,
                    RedFlag.model_version == version,
                    RedFlag.triggered.is_(True),
                )
            )
        )
    return q


def ordered(q: Select, sort: str) -> Select:
    key = {
        "score": RiskScore.score,
        "date": Tender.announced_on,
        "value": VALUE,
    }[sort.split("_")[0]]
    primary = key.desc().nulls_last() if sort.endswith("desc") else key.asc().nulls_last()
    return q.order_by(primary, Tender.source_tender_id)


def fired_flags(db: Session, version: str | None, tender_ids: list[int]) -> dict[int, list[str]]:
    if not tender_ids or version is None:
        return {}
    out: dict[int, list[str]] = {}
    rows = db.execute(
        select(RedFlag.tender_id, RedFlag.flag_code).where(
            RedFlag.tender_id.in_(tender_ids),
            RedFlag.model_version == version,
            RedFlag.triggered.is_(True),
        )
    ).all()
    order = {c: i for i, c in enumerate(FLAG_LABELS)}
    for tid, code in rows:
        out.setdefault(tid, []).append(code)
    for codes in out.values():
        codes.sort(key=lambda c: order.get(c, 99))
    return out


def item(row, flags: list[str]) -> dict:
    t: Tender = row[0]
    return {
        "id": t.id,
        "key": t.source_tender_id,
        "reference": t.reference_number,
        "title": t.title,
        "announced_on": t.announced_on,
        "procedure": t.procedure_type_raw,
        "institution": {"id": t.institution_id, "name": row.institution_name}
        if t.institution_id
        else None,
        "winner": {"id": t.winner_company_id, "name": row.winner_name, "nipt": row.winner_nipt}
        if t.winner_company_id
        else None,
        "ceiling": float(t.ceiling_value) if t.ceiling_value is not None else None,
        "value": float(t.winning_bid) if t.winning_bid is not None else None,
        "num_bidders": t.num_bidders,
        "subsector": {
            "code": row.subsector_code,
            "name": SUBSECTOR_NAMES.get(row.subsector_code, row.subsector_code),
        }
        if row.subsector_code
        else None,
        "score": None if row.score is None else round(row.score, 1),
        "level": level(row.score),
        "flags": flags,
    }

"""Idempotent upserts for institutions and companies (real dataset)."""

from dataclasses import dataclass, field

from app.models import Company, Dataset, Institution
from sqlalchemy import select
from sqlalchemy.orm import Session

from hena_pipeline.clean import clean_text, normalize_name, normalize_nipt, safe_company_name


@dataclass
class EntityStats:
    institutions_new: int = 0
    companies_new: int = 0
    companies_redacted: int = 0
    companies_without_nipt: int = 0
    redacted_examples: list[str] = field(default_factory=list)


def upsert_institution(
    db: Session, name: object, *, source_url: str | None, raw_id: int | None, stats: EntityStats
) -> Institution | None:
    display = clean_text(name)
    key = normalize_name(display)
    if not display or not key:
        return None
    inst = db.scalar(
        select(Institution).where(
            Institution.dataset == Dataset.real, Institution.name_normalized == key
        )
    )
    if inst is None:
        inst = Institution(
            dataset=Dataset.real,
            name=display,
            name_normalized=key,
            source_url=source_url,
            raw_document_id=raw_id,
        )
        db.add(inst)
        db.flush()
        stats.institutions_new += 1
    return inst


def upsert_company(
    db: Session,
    name: object,
    nipt_value: object,
    *,
    source_url: str | None,
    raw_id: int | None,
    stats: EntityStats,
) -> Company | None:
    """Company keyed by NIPT. Names that may be a natural person are replaced by a label."""
    nipt = normalize_nipt(nipt_value)
    display, redacted = safe_company_name(name, nipt)
    if redacted and nipt is None and clean_text(name) is None:
        return None
    key = normalize_name(display) or display.lower()

    company = None
    if nipt:
        company = db.scalar(
            select(Company).where(Company.dataset == Dataset.real, Company.nipt == nipt)
        )
    else:
        stats.companies_without_nipt += 1
        if not redacted:
            company = db.scalar(
                select(Company).where(
                    Company.dataset == Dataset.real,
                    Company.nipt.is_(None),
                    Company.name_normalized == key,
                )
            )
        else:
            return None  # no NIPT and no usable company name: nothing safe to store

    if company is None:
        company = Company(
            dataset=Dataset.real,
            nipt=nipt,
            name=display,
            name_normalized=key,
            source_url=source_url,
            raw_document_id=raw_id,
        )
        db.add(company)
        db.flush()
        stats.companies_new += 1
        if redacted:
            stats.companies_redacted += 1
            if len(stats.redacted_examples) < 5:
                stats.redacted_examples.append(display)
    return company

"""Database schema for Hëna.

Provenance model (see docs/data-model.md):

* ``real``      – values copied from public sources. They live in the core tables
                  (tenders, bids, companies, institutions, appeals) and are never
                  altered after cleaning. Every row carries ``source_url`` and a link
                  to the cached raw response (``raw_document_id``).
* ``derived``   – values computed from real documents. They live ONLY in
                  ``derived_values`` (with page + extracted text as evidence),
                  ``red_flags``, ``risk_scores`` and model-made ``subsector_labels``.
* ``simulated`` – values that exist ONLY for Sandbox mode, in ``sandbox_values``,
                  and are only ever rendered next to ``sandbox_aliases``
                  ("Spitali A", "Kompania B"), never next to a real name.

The ``dataset`` column separates the real dataset from the fictional Demo dataset
used for tests. No table stores names of individual people: shared ownership is
stored as a keyed hash (``company_owner_links.owner_key``).
"""

import enum
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

JSONType = JSON().with_variant(JSONB(), "postgresql")
Money = Numeric(18, 2)


class Role(enum.StrEnum):
    admin = "admin"
    analyst = "analyst"
    viewer = "viewer"


class Dataset(enum.StrEnum):
    real = "real"
    demo = "demo"


class Origin(enum.StrEnum):
    real = "real"
    derived = "derived"
    simulated = "simulated"


class EntityType(enum.StrEnum):
    tender = "tender"
    bid = "bid"
    company = "company"
    institution = "institution"
    appeal = "appeal"


class LabelSource(enum.StrEnum):
    analyst = "analyst"
    rule = "rule"
    model = "model"


def _enum(e: type[enum.Enum], name: str) -> SAEnum:
    return SAEnum(
        e,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=16,
        values_callable=lambda x: [m.value for m in x],
    )


def _ts_created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


# --------------------------------------------------------------------------- users


class User(Base):
    """Platform account. Deliberately has no email/phone column."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(80))
    role: Mapped[Role] = mapped_column(_enum(Role, "role"), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Incremented on password change/reset/deactivation to invalidate sessions.
    token_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = _ts_created()
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditEvent(Base):
    """Admin/security actions. Never contains passwords or secrets."""

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    target_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    details: Mapped[dict | None] = mapped_column(JSONType)
    created_at: Mapped[datetime] = _ts_created()


# ------------------------------------------------------------------ raw sources


class RawDocument(Base):
    """Cached raw HTTP response (stored on disk at ``storage_path``)."""

    __tablename__ = "raw_documents"
    __table_args__ = (UniqueConstraint("source", "url", name="uq_raw_documents_source_url"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    url: Mapped[str] = mapped_column(String(1024), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    http_status: Mapped[int] = mapped_column(Integer, nullable=False)
    content_type: Mapped[str | None] = mapped_column(String(128))
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)


class PipelineRun(Base):
    """Bookkeeping for resumable pipeline runs."""

    __tablename__ = "pipeline_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="running")
    started_at: Mapped[datetime] = _ts_created()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    params: Mapped[dict | None] = mapped_column(JSONType)
    cursor: Mapped[dict | None] = mapped_column(JSONType)
    stats: Mapped[dict | None] = mapped_column(JSONType)


# ------------------------------------------------------------- core (real) data


class Institution(Base):
    __tablename__ = "institutions"
    __table_args__ = (
        UniqueConstraint("dataset", "name_normalized", name="uq_institutions_dataset_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    dataset: Mapped[Dataset] = mapped_column(_enum(Dataset, "dataset"), nullable=False)
    name: Mapped[str] = mapped_column(String(512), nullable=False)
    name_normalized: Mapped[str] = mapped_column(String(512), nullable=False)
    nipt: Mapped[str | None] = mapped_column(String(16))
    city: Mapped[str | None] = mapped_column(String(128))
    source_url: Mapped[str | None] = mapped_column(String(1024))
    raw_document_id: Mapped[int | None] = mapped_column(
        ForeignKey("raw_documents.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = _ts_created()


class Company(Base):
    """Economic operator, normalized by NIPT (Albanian tax ID)."""

    __tablename__ = "companies"
    __table_args__ = (UniqueConstraint("dataset", "nipt", name="uq_companies_dataset_nipt"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    dataset: Mapped[Dataset] = mapped_column(_enum(Dataset, "dataset"), nullable=False)
    nipt: Mapped[str | None] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(512), nullable=False)
    name_normalized: Mapped[str] = mapped_column(String(512), nullable=False, index=True)
    legal_form: Mapped[str | None] = mapped_column(String(128))
    city: Mapped[str | None] = mapped_column(String(128))
    registered_on: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str | None] = mapped_column(String(64))
    source_url: Mapped[str | None] = mapped_column(String(1024))
    raw_document_id: Mapped[int | None] = mapped_column(
        ForeignKey("raw_documents.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = _ts_created()


class CompanyOwnerLink(Base):
    """Links a company to an owner/administrator WITHOUT storing the person.

    ``owner_key`` is an HMAC of the normalized person name computed by the
    pipeline with a secret key, so two companies sharing an owner can be linked
    ("pronar i përbashkët") while the person's name is never stored.
    """

    __tablename__ = "company_owner_links"
    __table_args__ = (
        UniqueConstraint("company_id", "owner_key", "relation", name="uq_owner_link"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    owner_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    relation: Mapped[str] = mapped_column(String(16), nullable=False, default="owner")
    source_url: Mapped[str | None] = mapped_column(String(1024))
    raw_document_id: Mapped[int | None] = mapped_column(
        ForeignKey("raw_documents.id", ondelete="SET NULL")
    )


class Subsector(Base):
    __tablename__ = "subsectors"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    name_sq: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Tender(Base):
    __tablename__ = "tenders"
    __table_args__ = (
        UniqueConstraint("dataset", "source_tender_id", name="uq_tenders_dataset_source_id"),
        Index("ix_tenders_announced_on", "announced_on"),
        Index("ix_tenders_reference_number", "reference_number"),
        Index("ix_tenders_institution_id", "institution_id"),
        Index("ix_tenders_winner_company_id", "winner_company_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    dataset: Mapped[Dataset] = mapped_column(_enum(Dataset, "dataset"), nullable=False)
    # Whose data this row holds: "openprocurement" (full tender) or "kpp" (a stub built
    # from a KPP appeal: reference, title, buyer, value). A later openprocurement load
    # for the same reference number fills the stub in place instead of duplicating it.
    source: Mapped[str] = mapped_column(
        String(32), nullable=False, default="openprocurement", server_default="openprocurement"
    )
    source_tender_id: Mapped[str] = mapped_column(String(64), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(1024))
    raw_document_id: Mapped[int | None] = mapped_column(
        ForeignKey("raw_documents.id", ondelete="SET NULL")
    )

    title: Mapped[str | None] = mapped_column(Text)
    reference_number: Mapped[str | None] = mapped_column(String(128))
    institution_id: Mapped[int | None] = mapped_column(
        ForeignKey("institutions.id", ondelete="SET NULL")
    )
    procedure_type: Mapped[str | None] = mapped_column(String(64))
    procedure_type_raw: Mapped[str | None] = mapped_column(String(256))
    contract_type: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str | None] = mapped_column(String(128))

    ceiling_value: Mapped[Decimal | None] = mapped_column(Money)  # fondi limit
    winning_bid: Mapped[Decimal | None] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="ALL")
    num_bidders: Mapped[int | None] = mapped_column(Integer)
    winner_company_id: Mapped[int | None] = mapped_column(
        ForeignKey("companies.id", ondelete="SET NULL")
    )

    announced_on: Mapped[date | None] = mapped_column(Date)
    submission_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    awarded_on: Mapped[date | None] = mapped_column(Date)
    contract_signed_on: Mapped[date | None] = mapped_column(Date)

    cpv_code: Mapped[str | None] = mapped_column(String(32))
    # Links to the source PDFs (stored, not downloaded).
    announcement_document_url: Mapped[str | None] = mapped_column(String(1024))
    criteria_document_url: Mapped[str | None] = mapped_column(String(1024))
    winner_notice_document_url: Mapped[str | None] = mapped_column(String(1024))
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _ts_created()

    institution: Mapped[Institution | None] = relationship()
    winner: Mapped[Company | None] = relationship()
    bids: Mapped[list["Bid"]] = relationship(back_populates="tender", cascade="all, delete-orphan")


class Bid(Base):
    __tablename__ = "bids"
    __table_args__ = (UniqueConstraint("tender_id", "company_id", name="uq_bids_tender_company"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(
        ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    bid_value: Mapped[Decimal | None] = mapped_column(Money)
    rank: Mapped[int | None] = mapped_column(Integer)
    is_winner: Mapped[bool | None] = mapped_column(Boolean)
    is_disqualified: Mapped[bool | None] = mapped_column(Boolean)
    status_raw: Mapped[str | None] = mapped_column(String(256))
    source_url: Mapped[str | None] = mapped_column(String(1024))

    tender: Mapped[Tender] = relationship(back_populates="bids")
    company: Mapped[Company] = relationship()


class Appeal(Base):
    """KPP (Komisioni i Prokurimit Publik) appeal, from the OCDS publication."""

    __tablename__ = "appeals"
    __table_args__ = (UniqueConstraint("dataset", "source_ocid", name="uq_appeals_dataset_ocid"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    dataset: Mapped[Dataset] = mapped_column(_enum(Dataset, "dataset"), nullable=False)
    source_ocid: Mapped[str] = mapped_column(String(128), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(1024))
    raw_document_id: Mapped[int | None] = mapped_column(
        ForeignKey("raw_documents.id", ondelete="SET NULL")
    )
    tender_id: Mapped[int | None] = mapped_column(
        ForeignKey("tenders.id", ondelete="SET NULL"), index=True
    )
    institution_id: Mapped[int | None] = mapped_column(
        ForeignKey("institutions.id", ondelete="SET NULL")
    )
    complainant_company_id: Mapped[int | None] = mapped_column(
        ForeignKey("companies.id", ondelete="SET NULL")
    )
    tender_reference: Mapped[str | None] = mapped_column(String(128), index=True)
    complaint_number: Mapped[str | None] = mapped_column(String(64))  # e.g. "2146/2023"
    filed_on: Mapped[date | None] = mapped_column(Date)
    decided_on: Mapped[date | None] = mapped_column(Date)
    decision_type: Mapped[str | None] = mapped_column(String(16))  # code, e.g. "VP", "VD-P"
    decision_raw: Mapped[str | None] = mapped_column(Text)
    # True only when the decision text itself says the complaint was accepted
    # (VD-P fully, VD partially). Final decisions (VP) don't state the outcome: null.
    upheld: Mapped[bool | None] = mapped_column(Boolean)


# ------------------------------------------------------------------ derived data


class SubsectorLabel(Base):
    """Subsector assignment: by an analyst (ground truth), a rule, or a model."""

    __tablename__ = "subsector_labels"
    __table_args__ = (Index("ix_subsector_labels_tender", "tender_id", "label_source"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(
        ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False
    )
    subsector_code: Mapped[str] = mapped_column(
        ForeignKey("subsectors.code", ondelete="RESTRICT"), nullable=False
    )
    label_source: Mapped[LabelSource] = mapped_column(
        _enum(LabelSource, "label_source"), nullable=False
    )
    labeled_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    confidence: Mapped[float | None] = mapped_column(Float)
    model_version: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = _ts_created()


class DerivedValue(Base):
    """A value computed from a real document, with the evidence that supports it."""

    __tablename__ = "derived_values"
    __table_args__ = (Index("ix_derived_values_entity", "entity_type", "entity_id", "field"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    entity_type: Mapped[EntityType] = mapped_column(
        _enum(EntityType, "entity_type"), nullable=False
    )
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False)
    field: Mapped[str] = mapped_column(String(64), nullable=False)
    value_numeric: Mapped[Decimal | None] = mapped_column(Numeric(24, 6))
    value_text: Mapped[str | None] = mapped_column(Text)
    unit: Mapped[str | None] = mapped_column(String(32))
    method: Mapped[str] = mapped_column(String(64), nullable=False)
    model_version: Mapped[str | None] = mapped_column(String(64))
    evidence_url: Mapped[str | None] = mapped_column(String(1024))
    evidence_page: Mapped[int | None] = mapped_column(Integer)
    evidence_text: Mapped[str | None] = mapped_column(Text)
    raw_document_id: Mapped[int | None] = mapped_column(
        ForeignKey("raw_documents.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = _ts_created()


class RedFlag(Base):
    __tablename__ = "red_flags"
    __table_args__ = (
        UniqueConstraint("tender_id", "flag_code", "model_version", name="uq_red_flags"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(
        ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    flag_code: Mapped[str] = mapped_column(String(48), nullable=False)
    triggered: Mapped[bool] = mapped_column(Boolean, nullable=False)
    observed_value: Mapped[float | None] = mapped_column(Float)
    threshold: Mapped[float | None] = mapped_column(Float)
    evidence: Mapped[dict | None] = mapped_column(JSONType)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    computed_at: Mapped[datetime] = _ts_created()


class RiskScore(Base):
    __tablename__ = "risk_scores"
    __table_args__ = (
        UniqueConstraint("tender_id", "model_version", name="uq_risk_scores"),
        CheckConstraint("score >= 0 AND score <= 100", name="ck_risk_scores_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(
        ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subsector_code: Mapped[str | None] = mapped_column(ForeignKey("subsectors.code"))
    score: Mapped[float] = mapped_column(Float, nullable=False)
    rule_component: Mapped[float | None] = mapped_column(Float)
    anomaly_component: Mapped[float | None] = mapped_column(Float)
    reasons: Mapped[list | None] = mapped_column(JSONType)  # SHAP-based reasons
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    computed_at: Mapped[datetime] = _ts_created()


# ------------------------------------------------------------- sandbox (simulated)


class SandboxAlias(Base):
    """Anonymized display name used in Sandbox mode ("Spitali A", "Kompania B")."""

    __tablename__ = "sandbox_aliases"
    __table_args__ = (
        UniqueConstraint("entity_type", "entity_id", name="uq_sandbox_alias_entity"),
        UniqueConstraint("entity_type", "alias", name="uq_sandbox_alias_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    entity_type: Mapped[EntityType] = mapped_column(
        _enum(EntityType, "entity_type"), nullable=False
    )
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False)
    alias: Mapped[str] = mapped_column(String(64), nullable=False)


class SandboxValue(Base):
    """Simulated value. May ONLY be rendered in Sandbox mode, next to aliases."""

    __tablename__ = "sandbox_values"
    __table_args__ = (UniqueConstraint("tender_id", "field", name="uq_sandbox_values"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(
        ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False
    )
    field: Mapped[str] = mapped_column(String(64), nullable=False)
    value_numeric: Mapped[Decimal | None] = mapped_column(Numeric(24, 6))
    value_text: Mapped[str | None] = mapped_column(Text)
    generator: Mapped[str] = mapped_column(String(64), nullable=False)
    seed: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = _ts_created()


SUBSECTORS: list[tuple[str, str]] = [
    ("imazheria", "Imazheria"),
    ("laboratori", "Laboratori"),
    ("pediatria", "Pediatria"),
    ("onkologjia", "Onkologjia"),
    ("kardiologjia", "Kardiologjia"),
    ("anestezi_reanimacion", "Anestezi dhe reanimacion"),
    ("kirurgjia_sallat", "Kirurgjia dhe sallat e operacionit"),
    ("ilacet_pergjithshme", "Ilaçet e përgjithshme"),
    ("tjeter", "Tjetër"),
]

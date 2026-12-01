"""Database schema for Hëna.

Provenance model (see docs/data-model.md):

* ``real``      – values copied from public sources. They live in the core tables
                  (tenders, bids, companies, institutions, appeals) and are never
                  altered after cleaning. Every row carries ``source_url`` and a link
                  to the cached raw response (``raw_document_id``).
* ``derived``   – values computed from real documents. They live ONLY in
                  ``derived_values`` (with page + extracted text as evidence),
                  ``red_flags``, ``risk_scores``, model-made ``subsector_labels``
                  and the company graph's ``network_*`` tables.

The app runs on synthetic data only (``dataset = demo``, ``tenders.source = 'synthetic'``,
see docs/synthetic-data.md); the real-data model above is kept for the unused pipeline.
The ``dataset`` column separates the real dataset from the fictional (synthetic) one.
No table stores names of individual people: shared ownership is stored as a keyed hash
(``company_owner_links.owner_key``).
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
    false,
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
    # When the user finished or skipped the first-time walkthrough (null: show it).
    tour_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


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

    Real data: ``owner_key`` is an HMAC of the normalized person name computed by the
    pipeline with a secret key. Synthetic data (v2): it is an anonymous code such as
    "P-0047"; no name ever existed. Either way two companies sharing an owner can be
    linked ("pronar i përbashkët") while no person is stored, and the key itself is
    never shown in the app.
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


# --------------------------------------------------------------- network signals
#
# Outputs of the company graph (app/graph/). Derived values, kept apart from the v1
# risk tables (red_flags, risk_scores), which the graph never changes. They are the
# inputs for a later risk model v2. ``model_version`` is the graph version.


class NetworkRun(Base):
    """One graph run: version, configuration and summary numbers (e.g. modularity)."""

    __tablename__ = "network_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    dataset: Mapped[Dataset] = mapped_column(_enum(Dataset, "dataset"), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    config: Mapped[dict | None] = mapped_column(JSONType)
    stats: Mapped[dict | None] = mapped_column(JSONType)
    computed_at: Mapped[datetime] = _ts_created()


class NetworkInstitutionSignal(Base):
    """Per institution: community, supplier concentration, drawing position."""

    __tablename__ = "network_institution_signals"
    __table_args__ = (
        UniqueConstraint("institution_id", "model_version", name="uq_network_institution"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    institution_id: Mapped[int] = mapped_column(
        ForeignKey("institutions.id", ondelete="CASCADE"), nullable=False
    )
    community: Mapped[int | None] = mapped_column(Integer)
    n_tenders: Mapped[int] = mapped_column(Integer, nullable=False)
    total_value: Mapped[float] = mapped_column(Float, nullable=False)
    n_suppliers: Mapped[int] = mapped_column(Integer, nullable=False)
    top1_company_id: Mapped[int | None] = mapped_column(
        ForeignKey("companies.id", ondelete="SET NULL")
    )
    top1_share: Mapped[float | None] = mapped_column(Float)
    top_k: Mapped[int] = mapped_column(Integer, nullable=False)
    topk_share: Mapped[float | None] = mapped_column(Float)
    hhi: Mapped[float | None] = mapped_column(Float)
    effective_suppliers: Mapped[float | None] = mapped_column(Float)
    top1_share_count: Mapped[float | None] = mapped_column(Float)
    rotation_pairs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    layout_x: Mapped[float | None] = mapped_column(Float)
    layout_y: Mapped[float | None] = mapped_column(Float)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    computed_at: Mapped[datetime] = _ts_created()


class NetworkCompanySignal(Base):
    """Per company: community, reach, dependence on one buyer, rotation evidence."""

    __tablename__ = "network_company_signals"
    __table_args__ = (UniqueConstraint("company_id", "model_version", name="uq_network_company"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    # null: never won and has no sister company in the graph, so it is not drawn
    community: Mapped[int | None] = mapped_column(Integer)
    n_buyers: Mapped[int] = mapped_column(Integer, nullable=False)
    wins: Mapped[int] = mapped_column(Integer, nullable=False)
    bids: Mapped[int] = mapped_column(Integer, nullable=False)
    total_value: Mapped[float] = mapped_column(Float, nullable=False)
    top_buyer_share: Mapped[float | None] = mapped_column(Float)
    n_co_bidders: Mapped[int] = mapped_column(Integer, nullable=False)
    rotation_pairs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_rotation_score: Mapped[float | None] = mapped_column(Float)
    # Sister companies: other companies with at least one owner in common, and the
    # number of tenders where this company bid together with one of them.
    shared_owner_companies: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    shared_owner_cobids: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    layout_x: Mapped[float | None] = mapped_column(Float)
    layout_y: Mapped[float | None] = mapped_column(Float)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    computed_at: Mapped[datetime] = _ts_created()


class NetworkTenderSignal(Base):
    """Per tender: the network context of its buyer and its winner."""

    __tablename__ = "network_tender_signals"
    __table_args__ = (UniqueConstraint("tender_id", "model_version", name="uq_network_tender"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(
        ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False
    )
    winner_community: Mapped[int | None] = mapped_column(Integer)
    institution_community: Mapped[int | None] = mapped_column(Integer)
    same_community: Mapped[bool | None] = mapped_column(Boolean)
    winner_share_value: Mapped[float | None] = mapped_column(Float)
    winner_share_count: Mapped[float | None] = mapped_column(Float)
    buyer_topk_share: Mapped[float | None] = mapped_column(Float)
    buyer_hhi: Mapped[float | None] = mapped_column(Float)
    # Two bidders of this tender share an owner; the pairs as [[company_a, company_b], …].
    shared_owner_cobid: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    shared_owner_pairs: Mapped[list | None] = mapped_column(JSONType)
    rotation_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    rotation_score: Mapped[float | None] = mapped_column(Float)
    rotation_partner_id: Mapped[int | None] = mapped_column(
        ForeignKey("companies.id", ondelete="SET NULL")
    )
    evidence: Mapped[dict | None] = mapped_column(JSONType)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    computed_at: Mapped[datetime] = _ts_created()


class NetworkRotationPair(Base):
    """Two companies that each won at least N tenders at one buyer in one subsector.

    ``flagged`` marks a possible bid rotation (see app/graph/rotation.py). Unflagged
    candidates are kept so a reviewer can see the near misses.
    """

    __tablename__ = "network_rotation_pairs"
    __table_args__ = (
        Index("ix_network_rotation_pairs_institution", "institution_id"),
        Index("ix_network_rotation_pairs_a", "company_a_id"),
        Index("ix_network_rotation_pairs_b", "company_b_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_a_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    company_b_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    institution_id: Mapped[int] = mapped_column(
        ForeignKey("institutions.id", ondelete="CASCADE"), nullable=False
    )
    subsector_code: Mapped[str] = mapped_column(ForeignKey("subsectors.code"), nullable=False)
    cell_tenders: Mapped[int] = mapped_column(Integer, nullable=False)
    wins_a: Mapped[int] = mapped_column(Integer, nullable=False)
    wins_b: Mapped[int] = mapped_column(Integer, nullable=False)
    bids_a: Mapped[int] = mapped_column(Integer, nullable=False)
    bids_b: Mapped[int] = mapped_column(Integer, nullable=False)
    co_bids_cell: Mapped[int] = mapped_column(Integer, nullable=False)
    co_bids_market: Mapped[int] = mapped_column(Integer, nullable=False)
    # Graph 1.2 (migration 0006): co-bids at this buyer where each beat the other at least
    # once (genuine competition), one-directional ones (cover bids), and the probability
    # of showing no genuine competition by chance (the rotation test, see rotation.py).
    contested_bids: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    cover_bids: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    alternation: Mapped[float] = mapped_column(Float, nullable=False)
    p_no_meeting: Mapped[float] = mapped_column(Float, nullable=False)
    p_chance: Mapped[float] = mapped_column(Float, nullable=False, server_default="1")
    joint_share: Mapped[float] = mapped_column(Float, nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    flagged: Mapped[bool] = mapped_column(Boolean, nullable=False)
    tender_ids: Mapped[list | None] = mapped_column(JSONType)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    computed_at: Mapped[datetime] = _ts_created()


# ------------------------------------------------- classifier, documents, LLM (3.3)
#
# Outputs of the subsector classifier (app/classifier/), the tender-document analysis
# (app/documents/) and the "Ma shpjego" explanations (app/explain/). Classifier labels go
# into subsector_labels with label_source="model"; the risk model only reads and replaces
# its own "rule" labels, so it is not affected.


class AiRun(Base):
    """One run of an AI component: version, configuration, mode and its report."""

    __tablename__ = "ai_runs"
    __table_args__ = (Index("ix_ai_runs_kind", "kind", "computed_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    dataset: Mapped[Dataset] = mapped_column(_enum(Dataset, "dataset"), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)  # subsector_classifier, …
    mode: Mapped[str | None] = mapped_column(String(16))  # llm | rules (documents)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    config: Mapped[dict | None] = mapped_column(JSONType)
    report: Mapped[dict | None] = mapped_column(JSONType)
    computed_at: Mapped[datetime] = _ts_created()


class TenderDocument(Base):
    """A tender's criteria document (synthetic: generated, fictional text)."""

    __tablename__ = "tender_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(
        ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    doc_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False, default="kriteret")
    title: Mapped[str | None] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="synthetic")
    created_at: Mapped[datetime] = _ts_created()


class DocumentAnalysis(Base):
    """What was extracted from one document, by the LLM or by the rule-based fallback.

    ``unit_price`` is derived: the tender's winning bid / the extracted quantity. Every
    extracted value keeps the document text it was read from (``*_evidence``).
    """

    __tablename__ = "document_analyses"
    __table_args__ = (UniqueConstraint("document_id", "mode", name="uq_document_analyses"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("tender_documents.id", ondelete="CASCADE"), nullable=False
    )
    tender_id: Mapped[int] = mapped_column(
        ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    mode: Mapped[str] = mapped_column(String(16), nullable=False)  # llm | rules
    provider: Mapped[str | None] = mapped_column(String(32))
    llm_model: Mapped[str | None] = mapped_column(String(64))
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    item: Mapped[str | None] = mapped_column(Text)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 3))
    unit: Mapped[str | None] = mapped_column(String(32))
    quantity_evidence: Mapped[str | None] = mapped_column(Text)
    unit_price: Mapped[Decimal | None] = mapped_column(Money)
    tailored: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tailored_requirements: Mapped[list | None] = mapped_column(JSONType)
    fallback_reason: Mapped[str | None] = mapped_column(Text)
    computed_at: Mapped[datetime] = _ts_created()


class TenderExplanation(Base):
    """A cached LLM "Ma shpjego" text, valid only for the facts it was written from."""

    __tablename__ = "tender_explanations"
    __table_args__ = (
        UniqueConstraint("tender_id", "facts_sha256", "mode", name="uq_tender_explanations"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(
        ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    facts_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    mode: Mapped[str] = mapped_column(String(16), nullable=False)
    provider: Mapped[str | None] = mapped_column(String(32))
    llm_model: Mapped[str | None] = mapped_column(String(64))
    text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = _ts_created()


# ----------------------------------------------------------- analyst feedback (4c)
#
# Human-in-the-loop labels. They are collected for a future model only: nothing reads
# them back into red_flags or risk_scores, so the frozen v2 scores never change.


class FeedbackLabel(enum.StrEnum):
    confirmed = "confirmed"  # "E konfirmuar si e dyshimtë"
    false_alarm = "false_alarm"  # "Alarm i rremë"
    unclear = "unclear"  # "E paqartë"


NOTE_MAX = 280


class TenderLabel(Base):
    """One analyst's judgement of one tender. A user has at most one label per tender
    and may change it; ``created_at`` is the first labelling, ``updated_at`` the last."""

    __tablename__ = "tender_labels"
    __table_args__ = (
        UniqueConstraint("tender_id", "user_id", name="uq_tender_labels_tender_user"),
        CheckConstraint(f"length(note) <= {NOTE_MAX}", name="ck_tender_labels_note_length"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(
        ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    label: Mapped[FeedbackLabel] = mapped_column(
        _enum(FeedbackLabel, "feedback_label"), nullable=False
    )
    note: Mapped[str | None] = mapped_column(String(NOTE_MAX))
    # What the model said when the label was given (the analyst saw this score).
    model_version: Mapped[str | None] = mapped_column(String(64))
    score_at_label: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = _ts_created()
    updated_at: Mapped[datetime] = _ts_created()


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

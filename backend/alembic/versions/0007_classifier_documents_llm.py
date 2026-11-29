"""Phase 3.3: AI runs, tender documents, document analyses, cached explanations.

The subsector classifier's labels go into the existing subsector_labels table
(label_source = "model"); nothing of the risk model or the graph is changed.

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def _ts(name: str) -> sa.Column:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False
    )


def upgrade() -> None:
    op.create_table(
        "ai_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "dataset",
            sa.Enum(
                "real", "demo", name="dataset", native_enum=False, create_constraint=True, length=16
            ),
            nullable=False,
        ),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("mode", sa.String(length=16), nullable=True),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("config", JSON, nullable=True),
        sa.Column("report", JSON, nullable=True),
        _ts("computed_at"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ai_runs_kind", "ai_runs", ["kind", "computed_at"])

    op.create_table(
        "tender_documents",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tender_id", sa.Integer(), nullable=False),
        sa.Column("doc_key", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        _ts("created_at"),
        sa.ForeignKeyConstraint(["tender_id"], ["tenders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("doc_key"),
    )
    op.create_index("ix_tender_documents_tender_id", "tender_documents", ["tender_id"])

    op.create_table(
        "document_analyses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("tender_id", sa.Integer(), nullable=False),
        sa.Column("mode", sa.String(length=16), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=True),
        sa.Column("llm_model", sa.String(length=64), nullable=True),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("item", sa.Text(), nullable=True),
        sa.Column("quantity", sa.Numeric(18, 3), nullable=True),
        sa.Column("unit", sa.String(length=32), nullable=True),
        sa.Column("quantity_evidence", sa.Text(), nullable=True),
        sa.Column("unit_price", sa.Numeric(18, 2), nullable=True),
        sa.Column("tailored", sa.Boolean(), nullable=False),
        sa.Column("tailored_requirements", JSON, nullable=True),
        sa.Column("fallback_reason", sa.Text(), nullable=True),
        _ts("computed_at"),
        sa.ForeignKeyConstraint(["document_id"], ["tender_documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tender_id"], ["tenders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("document_id", "mode", name="uq_document_analyses"),
    )
    op.create_index("ix_document_analyses_tender_id", "document_analyses", ["tender_id"])

    op.create_table(
        "tender_explanations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tender_id", sa.Integer(), nullable=False),
        sa.Column("facts_sha256", sa.String(length=64), nullable=False),
        sa.Column("mode", sa.String(length=16), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=True),
        sa.Column("llm_model", sa.String(length=64), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        _ts("created_at"),
        sa.ForeignKeyConstraint(["tender_id"], ["tenders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tender_id", "facts_sha256", "mode", name="uq_tender_explanations"),
    )
    op.create_index("ix_tender_explanations_tender_id", "tender_explanations", ["tender_id"])


def downgrade() -> None:
    op.drop_index("ix_tender_explanations_tender_id", table_name="tender_explanations")
    op.drop_table("tender_explanations")
    op.drop_index("ix_document_analyses_tender_id", table_name="document_analyses")
    op.drop_table("document_analyses")
    op.drop_index("ix_tender_documents_tender_id", table_name="tender_documents")
    op.drop_table("tender_documents")
    op.drop_index("ix_ai_runs_kind", table_name="ai_runs")
    op.drop_table("ai_runs")

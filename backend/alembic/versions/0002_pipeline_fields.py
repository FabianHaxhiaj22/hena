"""Phase 2 pipeline fields: tender source + document links, appeal decision details.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("tenders") as t:
        t.add_column(
            sa.Column(
                "source", sa.String(32), nullable=False, server_default="openprocurement"
            )
        )
        t.add_column(sa.Column("announcement_document_url", sa.String(1024), nullable=True))
        t.add_column(sa.Column("winner_notice_document_url", sa.String(1024), nullable=True))
        t.create_index("ix_tenders_reference_number", ["reference_number"])

    with op.batch_alter_table("appeals") as a:
        a.add_column(sa.Column("complaint_number", sa.String(64), nullable=True))
        a.add_column(sa.Column("decision_type", sa.String(16), nullable=True))
        a.create_index("ix_appeals_tender_reference", ["tender_reference"])


def downgrade() -> None:
    with op.batch_alter_table("appeals") as a:
        a.drop_index("ix_appeals_tender_reference")
        a.drop_column("decision_type")
        a.drop_column("complaint_number")

    with op.batch_alter_table("tenders") as t:
        t.drop_index("ix_tenders_reference_number")
        t.drop_column("winner_notice_document_url")
        t.drop_column("announcement_document_url")
        t.drop_column("source")

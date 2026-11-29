"""Shared-owner network signals: sister companies per company, and sister companies
bidding in the same tender.

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    with op.batch_alter_table("network_company_signals") as t:
        t.add_column(
            sa.Column("shared_owner_companies", sa.Integer(), nullable=False, server_default="0")
        )
        t.add_column(
            sa.Column("shared_owner_cobids", sa.Integer(), nullable=False, server_default="0")
        )
    with op.batch_alter_table("network_tender_signals") as t:
        t.add_column(
            sa.Column(
                "shared_owner_cobid", sa.Boolean(), nullable=False, server_default=sa.false()
            )
        )
        t.add_column(sa.Column("shared_owner_pairs", JSON, nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("network_tender_signals") as t:
        t.drop_column("shared_owner_pairs")
        t.drop_column("shared_owner_cobid")
    with op.batch_alter_table("network_company_signals") as t:
        t.drop_column("shared_owner_cobids")
        t.drop_column("shared_owner_companies")

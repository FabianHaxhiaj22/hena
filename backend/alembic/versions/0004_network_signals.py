"""Company graph outputs: network runs and network signals per tender, company and
institution, plus candidate bid-rotation pairs. The v1 risk tables are not touched.

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def _computed_at() -> sa.Column:
    return sa.Column(
        "computed_at",
        sa.DateTime(timezone=True),
        server_default=sa.text("CURRENT_TIMESTAMP"),
        nullable=False,
    )


def upgrade() -> None:
    op.create_table(
        "network_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "dataset",
            sa.Enum(
                "real", "demo", name="dataset", native_enum=False, create_constraint=True, length=16
            ),
            nullable=False,
        ),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("config", JSON, nullable=True),
        sa.Column("stats", JSON, nullable=True),
        _computed_at(),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "network_institution_signals",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.Integer(), nullable=False),
        sa.Column("community", sa.Integer(), nullable=True),
        sa.Column("n_tenders", sa.Integer(), nullable=False),
        sa.Column("total_value", sa.Float(), nullable=False),
        sa.Column("n_suppliers", sa.Integer(), nullable=False),
        sa.Column("top1_company_id", sa.Integer(), nullable=True),
        sa.Column("top1_share", sa.Float(), nullable=True),
        sa.Column("top_k", sa.Integer(), nullable=False),
        sa.Column("topk_share", sa.Float(), nullable=True),
        sa.Column("hhi", sa.Float(), nullable=True),
        sa.Column("effective_suppliers", sa.Float(), nullable=True),
        sa.Column("top1_share_count", sa.Float(), nullable=True),
        sa.Column("rotation_pairs", sa.Integer(), nullable=False),
        sa.Column("layout_x", sa.Float(), nullable=True),
        sa.Column("layout_y", sa.Float(), nullable=True),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        _computed_at(),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["top1_company_id"], ["companies.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "model_version", name="uq_network_institution"),
    )
    op.create_table(
        "network_company_signals",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("community", sa.Integer(), nullable=True),
        sa.Column("n_buyers", sa.Integer(), nullable=False),
        sa.Column("wins", sa.Integer(), nullable=False),
        sa.Column("bids", sa.Integer(), nullable=False),
        sa.Column("total_value", sa.Float(), nullable=False),
        sa.Column("top_buyer_share", sa.Float(), nullable=True),
        sa.Column("n_co_bidders", sa.Integer(), nullable=False),
        sa.Column("rotation_pairs", sa.Integer(), nullable=False),
        sa.Column("max_rotation_score", sa.Float(), nullable=True),
        sa.Column("layout_x", sa.Float(), nullable=True),
        sa.Column("layout_y", sa.Float(), nullable=True),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        _computed_at(),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "model_version", name="uq_network_company"),
    )
    op.create_table(
        "network_tender_signals",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tender_id", sa.Integer(), nullable=False),
        sa.Column("winner_community", sa.Integer(), nullable=True),
        sa.Column("institution_community", sa.Integer(), nullable=True),
        sa.Column("same_community", sa.Boolean(), nullable=True),
        sa.Column("winner_share_value", sa.Float(), nullable=True),
        sa.Column("winner_share_count", sa.Float(), nullable=True),
        sa.Column("buyer_topk_share", sa.Float(), nullable=True),
        sa.Column("buyer_hhi", sa.Float(), nullable=True),
        sa.Column("rotation_flag", sa.Boolean(), nullable=False),
        sa.Column("rotation_score", sa.Float(), nullable=True),
        sa.Column("rotation_partner_id", sa.Integer(), nullable=True),
        sa.Column("evidence", JSON, nullable=True),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        _computed_at(),
        sa.ForeignKeyConstraint(["tender_id"], ["tenders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["rotation_partner_id"], ["companies.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tender_id", "model_version", name="uq_network_tender"),
    )
    op.create_table(
        "network_rotation_pairs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("company_a_id", sa.Integer(), nullable=False),
        sa.Column("company_b_id", sa.Integer(), nullable=False),
        sa.Column("institution_id", sa.Integer(), nullable=False),
        sa.Column("subsector_code", sa.String(length=32), nullable=False),
        sa.Column("cell_tenders", sa.Integer(), nullable=False),
        sa.Column("wins_a", sa.Integer(), nullable=False),
        sa.Column("wins_b", sa.Integer(), nullable=False),
        sa.Column("bids_a", sa.Integer(), nullable=False),
        sa.Column("bids_b", sa.Integer(), nullable=False),
        sa.Column("co_bids_cell", sa.Integer(), nullable=False),
        sa.Column("co_bids_market", sa.Integer(), nullable=False),
        sa.Column("alternation", sa.Float(), nullable=False),
        sa.Column("p_no_meeting", sa.Float(), nullable=False),
        sa.Column("joint_share", sa.Float(), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("flagged", sa.Boolean(), nullable=False),
        sa.Column("tender_ids", JSON, nullable=True),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        _computed_at(),
        sa.ForeignKeyConstraint(["company_a_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["company_b_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subsector_code"], ["subsectors.code"]),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("network_rotation_pairs") as t:
        t.create_index("ix_network_rotation_pairs_institution", ["institution_id"])
        t.create_index("ix_network_rotation_pairs_a", ["company_a_id"])
        t.create_index("ix_network_rotation_pairs_b", ["company_b_id"])


def downgrade() -> None:
    with op.batch_alter_table("network_rotation_pairs") as t:
        t.drop_index("ix_network_rotation_pairs_b")
        t.drop_index("ix_network_rotation_pairs_a")
        t.drop_index("ix_network_rotation_pairs_institution")
    op.drop_table("network_rotation_pairs")
    op.drop_table("network_tender_signals")
    op.drop_table("network_company_signals")
    op.drop_table("network_institution_signals")
    op.drop_table("network_runs")

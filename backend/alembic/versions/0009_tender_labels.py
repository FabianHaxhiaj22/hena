"""Phase 4c: analysts' labels on tenders (human-in-the-loop feedback).

Labels are collected for a future model only; no risk table is touched.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _ts(name: str) -> sa.Column:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False
    )


def upgrade() -> None:
    op.create_table(
        "tender_labels",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tender_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column(
            "label",
            sa.Enum(
                "confirmed",
                "false_alarm",
                "unclear",
                name="feedback_label",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column("note", sa.String(length=280), nullable=True),
        sa.Column("model_version", sa.String(length=64), nullable=True),
        sa.Column("score_at_label", sa.Float(), nullable=True),
        _ts("created_at"),
        _ts("updated_at"),
        sa.CheckConstraint("length(note) <= 280", name="ck_tender_labels_note_length"),
        sa.ForeignKeyConstraint(["tender_id"], ["tenders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tender_id", "user_id", name="uq_tender_labels_tender_user"),
    )
    op.create_index("ix_tender_labels_tender_id", "tender_labels", ["tender_id"])
    op.create_index("ix_tender_labels_user_id", "tender_labels", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_tender_labels_user_id", table_name="tender_labels")
    op.drop_index("ix_tender_labels_tender_id", table_name="tender_labels")
    op.drop_table("tender_labels")

"""Graph 1.2: rotation judged at the buyer, with cover bids.

Adds to network_rotation_pairs the co-bids where the pair genuinely competed
(contested_bids), the one-directional ones (cover_bids) and the probability that the
pair shows no genuine competition by chance (p_chance, the rotation test since 1.2).

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("network_rotation_pairs") as t:
        t.add_column(sa.Column("contested_bids", sa.Integer(), nullable=False, server_default="0"))
        t.add_column(sa.Column("cover_bids", sa.Integer(), nullable=False, server_default="0"))
        t.add_column(sa.Column("p_chance", sa.Float(), nullable=False, server_default="1"))


def downgrade() -> None:
    with op.batch_alter_table("network_rotation_pairs") as t:
        t.drop_column("p_chance")
        t.drop_column("cover_bids")
        t.drop_column("contested_bids")

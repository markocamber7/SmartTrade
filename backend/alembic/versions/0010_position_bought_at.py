"""positions: purchase date

Revision ID: 0010_position_bought_at
Revises: 0009_manual_trade_exit
"""

import sqlalchemy as sa
from alembic import op

revision = "0010_position_bought_at"
down_revision = "0009_manual_trade_exit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("positions", sa.Column("bought_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("positions", "bought_at")

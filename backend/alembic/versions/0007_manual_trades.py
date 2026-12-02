"""manual trades for hand backtesting

Revision ID: 0007_manual_trades
Revises: 0006_opportunities
"""

import sqlalchemy as sa
from alembic import op

revision = "0007_manual_trades"
down_revision = "0006_opportunities"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "manual_trades",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), index=True),
        sa.Column("symbol", sa.String(32), nullable=False, index=True),
        sa.Column("timeframe", sa.String(8), nullable=False),
        sa.Column("direction", sa.String(8), nullable=False),
        sa.Column("time", sa.Integer(), nullable=False),
        sa.Column("entry", sa.Float(), nullable=False),
        sa.Column("stop", sa.Float(), nullable=False),
        sa.Column("target", sa.Float(), nullable=True),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("outcome", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
    )


def downgrade() -> None:
    op.drop_table("manual_trades")

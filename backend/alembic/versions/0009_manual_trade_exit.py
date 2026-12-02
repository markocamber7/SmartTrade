"""manual trades: own exit and tags (dry-run replay backtesting)

Revision ID: 0009_manual_trade_exit
Revises: 0008_executed_trades
"""

import sqlalchemy as sa
from alembic import op

revision = "0009_manual_trade_exit"
down_revision = "0008_executed_trades"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("manual_trades", sa.Column("tags", sa.JSON(), nullable=True))
    op.add_column("manual_trades", sa.Column("exit_time", sa.Integer(), nullable=True))
    op.add_column("manual_trades", sa.Column("exit_price", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("manual_trades", "exit_price")
    op.drop_column("manual_trades", "exit_time")
    op.drop_column("manual_trades", "tags")

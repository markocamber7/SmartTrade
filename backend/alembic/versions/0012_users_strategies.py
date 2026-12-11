"""multi-user: admin/active flags, per-user strategies, signals owned by a user/strategy

Revision ID: 0012_users_strategies
Revises: 0011_knowledge
"""

import sqlalchemy as sa
from alembic import op

revision = "0012_users_strategies"
down_revision = "0011_knowledge"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("is_admin", sa.Boolean, nullable=False, server_default=sa.false()))
    op.add_column("users", sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()))
    # the first (token) user is the admin who adds the others by hand
    op.execute("UPDATE users SET is_admin = true WHERE id = (SELECT MIN(id) FROM users)")
    op.create_table(
        "user_strategies",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("family", sa.String(32), nullable=False),
        sa.Column("params", sa.JSON),
        sa.Column("ui_params", sa.JSON),
        sa.Column("symbols", sa.JSON),
        sa.Column("market", sa.String(16), nullable=False, server_default="fx"),
        sa.Column("tf", sa.String(8), nullable=False, server_default="M5"),
        sa.Column("backtest", sa.JSON),
        sa.Column("rules_text", sa.Text),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("source", sa.String(32), nullable=False, server_default="replay"),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.Column("activated_at", sa.DateTime(timezone=True)),
    )
    op.add_column(
        "trade_signals",
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
    )
    op.add_column(
        "trade_signals",
        sa.Column("strategy_id", sa.Integer, sa.ForeignKey("user_strategies.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index("ix_trade_signals_user_id", "trade_signals", ["user_id"])
    op.create_index("ix_trade_signals_strategy_id", "trade_signals", ["strategy_id"])


def downgrade() -> None:
    op.drop_index("ix_trade_signals_strategy_id", "trade_signals")
    op.drop_index("ix_trade_signals_user_id", "trade_signals")
    op.drop_column("trade_signals", "strategy_id")
    op.drop_column("trade_signals", "user_id")
    op.drop_table("user_strategies")
    op.drop_column("users", "active")
    op.drop_column("users", "is_admin")

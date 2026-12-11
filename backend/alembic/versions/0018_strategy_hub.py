"""Trading Bot preferences, taken/skipped signals and strategy change requests

Revision ID: 0018_strategy_hub
Revises: 0017_signal_sources
"""

import sqlalchemy as sa
from alembic import op

revision = "0018_strategy_hub"
down_revision = "0017_signal_sources"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("bot_prefs", sa.JSON, nullable=True))
    op.create_table(
        "signal_takes",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), index=True),
        sa.Column("item_key", sa.String(200), nullable=False),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("taken", sa.Boolean, nullable=False),
        sa.Column("trade_id", sa.Integer, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("user_id", "item_key"),
    )
    op.create_table(
        "strategy_changes",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), index=True),
        sa.Column("strategy_key", sa.String(64), index=True),
        sa.Column("text", sa.Text),
        sa.Column("files", sa.JSON),
        sa.Column("status", sa.String(24)),
        sa.Column("created_at", sa.DateTime(timezone=True)),
    )


def downgrade() -> None:
    op.drop_table("strategy_changes")
    op.drop_table("signal_takes")
    op.drop_column("users", "bot_prefs")

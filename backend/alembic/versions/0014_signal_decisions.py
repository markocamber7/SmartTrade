"""signal decisions (journal linked to signals: took it, skipped it, missed it, why)

Revision ID: 0014_signal_decisions
Revises: 0013_audit_log
"""

import sqlalchemy as sa
from alembic import op

revision = "0014_signal_decisions"
down_revision = "0013_audit_log"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "signal_decisions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False),
        sa.Column(
            "signal_id", sa.Integer, sa.ForeignKey("trade_signals.id", ondelete="CASCADE"), index=True, nullable=False
        ),
        sa.Column("decision", sa.String(12), nullable=False),
        sa.Column("reason", sa.String(500)),
        sa.Column("tags", sa.JSON),
        sa.Column("result_r", sa.Float),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("user_id", "signal_id"),
    )


def downgrade() -> None:
    op.drop_table("signal_decisions")

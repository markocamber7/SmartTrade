"""agentski stol: judge verdicts and their paper outcomes

Revision ID: 0016_agent_verdicts
Revises: 0015_prop_rules
"""

import sqlalchemy as sa
from alembic import op

revision = "0016_agent_verdicts"
down_revision = "0015_prop_rules"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_verdicts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("source", sa.String(8), nullable=False),
        sa.Column("symbol", sa.String(32), nullable=False),
        sa.Column("day", sa.String(10), nullable=False),
        sa.Column("price", sa.Float, nullable=False),
        sa.Column("direction", sa.Integer, nullable=False),
        sa.Column("verdict", sa.String(8), nullable=False),
        sa.Column("vetoed", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("bull", sa.Float, nullable=False),
        sa.Column("bear", sa.Float, nullable=False),
        sa.Column("target", sa.Float, nullable=True),
        sa.Column("invalidation", sa.Float, nullable=True),
        sa.Column("rr", sa.Float, nullable=True),
        sa.Column("detail", sa.JSON, nullable=True),
        sa.Column("is_demo", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(8), nullable=False, server_default="open"),
        sa.Column("outcome", sa.String(16), nullable=True),
        sa.Column("r", sa.Float, nullable=True),
        sa.Column("control_r", sa.Float, nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    for col in ("user_id", "symbol", "day", "created_at"):
        op.create_index(f"ix_agent_verdicts_{col}", "agent_verdicts", [col])


def downgrade() -> None:
    op.drop_table("agent_verdicts")

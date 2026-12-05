"""account settings, chart drawings, setup reviews

Revision ID: 0003_desk
Revises: 0002_widen_agreement
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_desk"
down_revision = "0002_widen_agreement"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("account_size", sa.Float(), nullable=False, server_default="10000"))
    op.add_column("users", sa.Column("account_currency", sa.String(3), nullable=False, server_default="EUR"))
    op.create_table(
        "chart_drawings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), index=True),
        sa.Column("symbol", sa.String(32), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "symbol"),
    )
    op.create_table(
        "setup_reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), index=True),
        sa.Column("symbol", sa.String(32), nullable=False, index=True),
        sa.Column("timeframe", sa.String(8), nullable=False),
        sa.Column("element", sa.String(32), nullable=False),
        sa.Column("element_time", sa.Integer(), nullable=True),
        sa.Column("verdict", sa.String(8), nullable=False),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
    )


def downgrade() -> None:
    op.drop_table("setup_reviews")
    op.drop_table("chart_drawings")
    op.drop_column("users", "account_currency")
    op.drop_column("users", "account_size")

"""audit log (who did what; blocked logins)

Revision ID: 0013_audit_log
Revises: 0012_users_strategies
"""

import sqlalchemy as sa
from alembic import op

revision = "0013_audit_log"
down_revision = "0012_users_strategies"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "audit_log",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), index=True),
        sa.Column("action", sa.String(48), nullable=False),
        sa.Column("detail", sa.JSON),
        sa.Column("ip", sa.String(64)),
        sa.Column("created_at", sa.DateTime(timezone=True), index=True),
    )


def downgrade() -> None:
    op.drop_table("audit_log")

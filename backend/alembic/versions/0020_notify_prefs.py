"""Per-user notification channels (push / e-mail) per group

Revision ID: 0020_notify_prefs
Revises: 0019_accounts
"""

import sqlalchemy as sa
from alembic import op

revision = "0020_notify_prefs"
down_revision = "0019_accounts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("notify_prefs", sa.JSON, nullable=True))


def downgrade() -> None:
    op.drop_column("users", "notify_prefs")

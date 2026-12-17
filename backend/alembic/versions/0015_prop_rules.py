"""prop-firm protection rules per user

Revision ID: 0015_prop_rules
Revises: 0014_signal_decisions
"""

import sqlalchemy as sa
from alembic import op

revision = "0015_prop_rules"
down_revision = "0014_signal_decisions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("prop_rules", sa.JSON, nullable=True))


def downgrade() -> None:
    op.drop_column("users", "prop_rules")

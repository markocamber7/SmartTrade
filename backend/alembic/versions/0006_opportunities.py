"""user toggle for opportunity notifications

Revision ID: 0006_opportunities
Revises: 0005_tools
"""

import sqlalchemy as sa
from alembic import op

revision = "0006_opportunities"
down_revision = "0005_tools"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("notify_opportunities", sa.Boolean(), nullable=False, server_default=sa.true()))


def downgrade() -> None:
    op.drop_column("users", "notify_opportunities")

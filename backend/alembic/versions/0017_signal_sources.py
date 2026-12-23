"""per-user choice of which strategies send signal pushes

Revision ID: 0017_signal_sources
Revises: 0016_agent_verdicts
"""

import sqlalchemy as sa
from alembic import op

revision = "0017_signal_sources"
down_revision = "0016_agent_verdicts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("signal_sources", sa.JSON, nullable=True))


def downgrade() -> None:
    op.drop_column("users", "signal_sources")

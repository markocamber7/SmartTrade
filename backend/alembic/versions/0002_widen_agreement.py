"""widen scan_results.agreement

Revision ID: 0002_widen_agreement
Revises: 2a80ce5b9948
"""

import sqlalchemy as sa
from alembic import op

revision = "0002_widen_agreement"
down_revision = "2a80ce5b9948"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("scan_results") as b:
        b.alter_column("agreement", type_=sa.String(64), existing_type=sa.String(16))


def downgrade() -> None:
    with op.batch_alter_table("scan_results") as b:
        b.alter_column("agreement", type_=sa.String(16), existing_type=sa.String(64))

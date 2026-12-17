"""news desk recommendations and weights

Revision ID: 0004_news_desk
Revises: 0003_desk
"""

import sqlalchemy as sa
from alembic import op

revision = "0004_news_desk"
down_revision = "0003_desk"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("news_weights", sa.JSON(), nullable=True))
    op.create_table(
        "news_recs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("symbol", sa.String(32), nullable=False, index=True),
        sa.Column("rec", sa.String(16), nullable=False),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("confidence", sa.String(8), nullable=False),
        sa.Column("components", sa.JSON(), nullable=False),
        sa.Column("price", sa.Float(), nullable=True),
        sa.Column("bench_price", sa.Float(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column("outcomes", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
    )


def downgrade() -> None:
    op.drop_table("news_recs")
    op.drop_column("users", "news_weights")

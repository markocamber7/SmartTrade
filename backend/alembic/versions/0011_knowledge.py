"""knowledge base: sources, documents (transcripts/notes), strategy ideas

Revision ID: 0011_knowledge
Revises: 0010_position_bought_at
"""

import sqlalchemy as sa
from alembic import op

revision = "0011_knowledge"
down_revision = "0010_position_bought_at"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "kb_sources",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(100), nullable=False, unique=True),
        sa.Column("platform", sa.String(16), nullable=False),
        sa.Column("url", sa.String(500)),
        sa.Column("note", sa.String(500)),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "kb_docs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("source_id", sa.Integer, sa.ForeignKey("kb_sources.id", ondelete="SET NULL")),
        sa.Column("author", sa.String(100)),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("url", sa.String(500), index=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("text", sa.Text, nullable=False, server_default=""),
        sa.Column("concepts", sa.JSON),
        sa.Column("writeup", sa.Text),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), index=True),
    )
    op.create_table(
        "kb_ideas",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("doc_id", sa.Integer, sa.ForeignKey("kb_docs.id", ondelete="SET NULL")),
        sa.Column("key", sa.String(64), nullable=False, unique=True),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("family", sa.String(32), nullable=False),
        sa.Column("concepts", sa.JSON),
        sa.Column("grid", sa.JSON),
        sa.Column("rules", sa.JSON),
        sa.Column("status", sa.String(16), nullable=False, server_default="queued"),
        sa.Column("results", sa.JSON),
        sa.Column("created_at", sa.DateTime(timezone=True), index=True),
        sa.Column("tested_at", sa.DateTime(timezone=True)),
    )


def downgrade() -> None:
    op.drop_table("kb_ideas")
    op.drop_table("kb_docs")
    op.drop_table("kb_sources")

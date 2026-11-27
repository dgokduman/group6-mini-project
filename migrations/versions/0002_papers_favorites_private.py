"""papers + favorites tables, is_private on users

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-28

app_rw gets access to the new tables by itself (default privileges from 0001).
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("is_private", sa.Boolean(), server_default=sa.false(), nullable=False))

    op.create_table(
        "papers",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("publication_year", sa.Integer(), nullable=True),
        sa.Column("doi", sa.String(length=255), nullable=True),
        sa.Column("cited_by_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("open_access_url", sa.Text(), nullable=True),
        sa.Column("authors", sa.JSON(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "favorites",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("paper_id", sa.String(length=32), sa.ForeignKey("papers.id"), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", "paper_id", name="uq_favorites_user_paper"),
    )


def downgrade():
    op.drop_table("favorites")
    op.drop_table("papers")
    op.drop_column("users", "is_private")

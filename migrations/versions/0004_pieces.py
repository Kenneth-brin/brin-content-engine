"""Pieces: what the engine makes from a picked idea.

Revision ID: 0004_pieces
Revises: 0003_ideas
Create Date: 2026-12-08
"""

import sqlalchemy as sa
from alembic import op

revision = "0004_pieces"
down_revision = "0003_ideas"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pieces",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("idea_id", sa.Integer, sa.ForeignKey("ideas.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("run_date", sa.Date, nullable=False),
        sa.Column("format", sa.String(16), nullable=False),
        sa.Column("template", sa.String(64)),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
        sa.Column("script", sa.Text),
        sa.Column("variables", sa.Text),
        sa.Column("captions", sa.Text),
        sa.Column("gate_notes", sa.Text),
        sa.Column("detail", sa.Text),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_pieces_run_date", "pieces", ["run_date"])


def downgrade() -> None:
    op.drop_index("ix_pieces_run_date", table_name="pieces")
    op.drop_table("pieces")

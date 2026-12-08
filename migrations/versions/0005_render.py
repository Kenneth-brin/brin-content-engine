"""Rendering: where each piece's video is, its checksum and the automatic QA.

Revision ID: 0005_render
Revises: 0004_pieces
Create Date: 2026-12-08
"""

import sqlalchemy as sa
from alembic import op

revision = "0005_render"
down_revision = "0004_pieces"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("pieces") as batch:
        batch.add_column(sa.Column("render_attempts", sa.Integer, nullable=False, server_default="0"))
        batch.add_column(sa.Column("video_path", sa.Text))
        batch.add_column(sa.Column("video_sha256", sa.String(64)))
        batch.add_column(sa.Column("qa", sa.Text))
        batch.add_column(sa.Column("rendered_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    with op.batch_alter_table("pieces") as batch:
        batch.drop_column("rendered_at")
        batch.drop_column("qa")
        batch.drop_column("video_sha256")
        batch.drop_column("video_path")
        batch.drop_column("render_attempts")

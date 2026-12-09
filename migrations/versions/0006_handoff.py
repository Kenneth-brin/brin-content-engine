"""Hand-off to the social poster: each piece's Drive folder and its attempts.

Revision ID: 0006_handoff
Revises: 0005_render
Create Date: 2026-12-08
"""

import sqlalchemy as sa
from alembic import op

revision = "0006_handoff"
down_revision = "0005_render"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("pieces") as batch:
        batch.add_column(sa.Column("drive_folder_id", sa.String(128)))
        batch.add_column(sa.Column("handoff_attempts", sa.Integer, nullable=False, server_default="0"))
        batch.add_column(sa.Column("handed_off_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    with op.batch_alter_table("pieces") as batch:
        batch.drop_column("handed_off_at")
        batch.drop_column("handoff_attempts")
        batch.drop_column("drive_folder_id")

"""Following posts through the poster: posted, rejected and remade, turned down.

Revision ID: 0007_tracking
Revises: 0006_handoff
Create Date: 2026-12-09
"""

import sqlalchemy as sa
from alembic import op

revision = "0007_tracking"
down_revision = "0006_handoff"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("pieces") as batch:
        batch.add_column(sa.Column("revision", sa.Integer, nullable=False, server_default="0"))
        batch.add_column(sa.Column("feedback", sa.Text))
        batch.add_column(sa.Column("cycle_on", sa.Date))
        batch.add_column(sa.Column("rejected_seen_at", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("posted_at", sa.DateTime(timezone=True)))
    with op.batch_alter_table("ideas") as batch:
        batch.add_column(sa.Column("founder_feedback", sa.Text))


def downgrade() -> None:
    with op.batch_alter_table("ideas") as batch:
        batch.drop_column("founder_feedback")
    with op.batch_alter_table("pieces") as batch:
        batch.drop_column("posted_at")
        batch.drop_column("rejected_seen_at")
        batch.drop_column("cycle_on")
        batch.drop_column("feedback")
        batch.drop_column("revision")

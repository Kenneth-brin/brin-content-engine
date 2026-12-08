"""Ideas and the daily email: batches, ideas, the day's pick and email links.

Revision ID: 0003_ideas
Revises: 0002_research
Create Date: 2026-12-07
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_ideas"
down_revision = "0002_research"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "idea_batches",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("run_date", sa.Date, nullable=False),
        sa.Column("slot", sa.Integer, nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("suggestion", sa.Text),
        sa.Column("requested_by", sa.String(320)),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("detail", sa.Text),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("run_date", "slot", name="uq_idea_batches_day_slot"),
    )
    op.create_index("ix_idea_batches_run_date", "idea_batches", ["run_date"])
    op.create_table(
        "ideas",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("batch_id", sa.Integer, sa.ForeignKey("idea_batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rank", sa.Integer, nullable=False),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("format", sa.String(16), nullable=False),
        sa.Column("stream", sa.String(32), nullable=False),
        sa.Column("hook", sa.Text, nullable=False),
        sa.Column("angle", sa.Text, nullable=False),
        sa.Column("cta", sa.Text, nullable=False),
        sa.Column("label", sa.String(16), nullable=False),
        sa.Column("cluster_id", sa.Integer),
        sa.Column("evidence_summary", sa.Text, nullable=False),
        sa.Column("sources", sa.Text, nullable=False),
        sa.Column("newest_evidence_on", sa.Date),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("gate_notes", sa.Text),
        sa.Column("banked_from_id", sa.Integer),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ideas_batch_id", "ideas", ["batch_id"])
    op.create_table(
        "day_picks",
        sa.Column("run_date", sa.Date, primary_key=True),
        sa.Column("idea_id", sa.Integer, sa.ForeignKey("ideas.id", ondelete="CASCADE"), nullable=False),
        sa.Column("picked_by", sa.String(320), nullable=False),
        sa.Column("automatic", sa.Boolean, nullable=False),
        sa.Column("picked_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "idea_links",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("digest", sa.String(64), nullable=False, unique=True),
        sa.Column("purpose", sa.String(16), nullable=False),
        sa.Column("batch_id", sa.Integer, sa.ForeignKey("idea_batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("idea_id", sa.Integer, sa.ForeignKey("ideas.id", ondelete="CASCADE")),
        sa.Column("recipient", sa.String(320), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_idea_links_batch_id", "idea_links", ["batch_id"])


def downgrade() -> None:
    op.drop_index("ix_idea_links_batch_id", table_name="idea_links")
    op.drop_table("idea_links")
    op.drop_table("day_picks")
    op.drop_index("ix_ideas_batch_id", table_name="ideas")
    op.drop_table("ideas")
    op.drop_index("ix_idea_batches_run_date", table_name="idea_batches")
    op.drop_table("idea_batches")

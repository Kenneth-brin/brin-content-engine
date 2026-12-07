"""Research: plans, runs per option, evidence and clusters.

Revision ID: 0002_research
Revises: 0001_foundation
Create Date: 2026-12-07
"""

import sqlalchemy as sa
from alembic import op

revision = "0002_research"
down_revision = "0001_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "research_plans",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("job_run_id", sa.Integer, sa.ForeignKey("job_runs.id", ondelete="SET NULL")),
        sa.Column("run_date", sa.Date, nullable=False),
        sa.Column("streams", sa.String(200), nullable=False),
        sa.Column("queries", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_research_plans_run_date", "research_plans", ["run_date"])
    op.create_table(
        "research_runs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("plan_id", sa.Integer, sa.ForeignKey("research_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("option", sa.String(1), nullable=False),
        sa.Column("gatherer_model", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("detail", sa.Text),
        sa.Column("searches", sa.Integer, nullable=False),
        sa.Column("fetches", sa.Integer, nullable=False),
        sa.Column("items_found", sa.Integer, nullable=False),
        sa.Column("items_rejected", sa.Integer, nullable=False),
        sa.Column("items_kept", sa.Integer, nullable=False),
        sa.Column("gathered_streams", sa.String(200), nullable=False),
        sa.Column("cost_usd", sa.Numeric(12, 6), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("plan_id", "option", name="uq_research_runs_plan_option"),
    )
    op.create_table(
        "evidence_clusters",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("research_run_id", sa.Integer, sa.ForeignKey("research_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("stream", sa.String(32), nullable=False),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("summary", sa.Text, nullable=False),
        sa.Column("evidence_count", sa.Integer, nullable=False),
        sa.Column("newest_on", sa.Date),
        sa.Column("similar_to_recent", sa.Boolean, nullable=False),
        sa.Column("fresh", sa.Boolean, nullable=False),
        sa.Column("score", sa.Numeric(6, 4), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_evidence_clusters_research_run_id", "evidence_clusters", ["research_run_id"])
    op.create_table(
        "evidence",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("research_run_id", sa.Integer, sa.ForeignKey("research_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("cluster_id", sa.Integer, sa.ForeignKey("evidence_clusters.id", ondelete="SET NULL")),
        sa.Column("stream", sa.String(32), nullable=False),
        sa.Column("url", sa.Text, nullable=False),
        sa.Column("site", sa.String(200), nullable=False),
        sa.Column("source_type", sa.String(32), nullable=False),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("quote", sa.Text, nullable=False),
        sa.Column("quote_verified", sa.Boolean, nullable=False),
        sa.Column("published_on", sa.Date),
        sa.Column("upvotes", sa.Integer),
        sa.Column("comments", sa.Integer),
        sa.Column("why_relevant", sa.Text, nullable=False),
        sa.Column("kept", sa.Boolean, nullable=False),
        sa.Column("relevance", sa.Integer),
        sa.Column("product_fit", sa.Integer),
        sa.Column("judge_reason", sa.Text),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("research_run_id", "url", name="uq_evidence_run_url"),
    )
    op.create_index("ix_evidence_research_run_id", "evidence", ["research_run_id"])
    op.create_index("ix_evidence_url", "evidence", ["url"])
    with op.batch_alter_table("usage_entries") as batch:
        batch.add_column(sa.Column("research_run_id", sa.Integer))
    op.create_index("ix_usage_entries_research_run_id", "usage_entries", ["research_run_id"])


def downgrade() -> None:
    op.drop_index("ix_usage_entries_research_run_id", table_name="usage_entries")
    with op.batch_alter_table("usage_entries") as batch:
        batch.drop_column("research_run_id")
    op.drop_index("ix_evidence_url", table_name="evidence")
    op.drop_index("ix_evidence_research_run_id", table_name="evidence")
    op.drop_table("evidence")
    op.drop_index("ix_evidence_clusters_research_run_id", table_name="evidence_clusters")
    op.drop_table("evidence_clusters")
    op.drop_table("research_runs")
    op.drop_index("ix_research_plans_run_date", table_name="research_plans")
    op.drop_table("research_plans")

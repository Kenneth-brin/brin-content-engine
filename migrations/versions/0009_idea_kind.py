"""An idea's kind (super creative, educational, selling), its video style and its story shape: the director's choices.

Revision ID: 0009_idea_kind
Revises: 0008_dashboard
Create Date: 2026-12-29
"""

import sqlalchemy as sa
from alembic import op

revision = "0009_idea_kind"
down_revision = "0008_dashboard"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ideas", sa.Column("kind", sa.String(16)))
    op.add_column("ideas", sa.Column("style", sa.String(32)))
    op.add_column("ideas", sa.Column("shape", sa.String(32)))


def downgrade() -> None:
    op.drop_column("ideas", "shape")
    op.drop_column("ideas", "style")
    op.drop_column("ideas", "kind")

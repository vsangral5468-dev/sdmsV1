"""Mark official communication dates as manually entered, not inferred.

Revision ID: e1f6a9c3b802
Revises: d4c9a7b1e630
"""
from alembic import op
import sqlalchemy as sa

revision = "e1f6a9c3b802"
down_revision = "d4c9a7b1e630"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "draft_dispatch_register",
        sa.Column(
            "communication_date_is_manual",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        schema="public",
    )
    # A date copied from an actual dispatch is historical evidence and retained.
    op.execute("""
        UPDATE public.draft_dispatch_register
        SET communication_date_is_manual = true
        WHERE dispatch_id IS NOT NULL
    """)
    # Dates inferred from draft timestamps are not official communication dates.
    op.execute("""
        UPDATE public.draft_dispatch_register
        SET communication_date = NULL
        WHERE dispatch_id IS NULL
          AND communication_date_is_manual = false
    """)


def downgrade() -> None:
    op.drop_column("draft_dispatch_register", "communication_date_is_manual", schema="public")

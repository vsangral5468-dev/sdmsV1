"""Populate dispatch register assignees from linked completed Work Tasks.

Revision ID: b8e6c3d1a902
Revises: f4c8d2a91b70
"""
from alembic import op

revision = "b8e6c3d1a902"
down_revision = "f4c8d2a91b70"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        UPDATE public.draft_dispatch_register rr
        SET assigned_to_user_id = wt.assigned_to_user_id::text,
            updated_at = now()
        FROM public.drafts d
        JOIN public.work_tasks wt
          ON wt.id::text = d.linked_work_task_id::text
        WHERE rr.draft_id::text = d.id::text
          AND rr.assigned_to_user_id IS NULL
          AND wt.assigned_to_user_id IS NOT NULL
    """)


def downgrade() -> None:
    # Keep populated register metadata; it is historical correspondence data.
    pass

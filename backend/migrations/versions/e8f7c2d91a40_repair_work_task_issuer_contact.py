"""Repair the Work Tasks issuer-contact column if it is absent.

The original Work Tasks migration adds this field. This guarded follow-up repairs
databases that recorded the later merge revision but are missing the column.
Existing tasks are retained and issuer references are backfilled from linked DAKs.
"""
from alembic import op

revision = "e8f7c2d91a40"
down_revision = "d7e4a91c2f60"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE public.work_tasks
        ADD COLUMN IF NOT EXISTS task_issued_by_contact_id text
    """)
    op.execute("""
        UPDATE public.work_tasks AS wt
        SET task_issued_by_contact_id = dr.sender_contact_id
        FROM public.document_receipts AS dr
        WHERE wt.receipt_id::text = dr.id::text
          AND wt.task_issued_by_contact_id IS NULL
          AND dr.sender_contact_id IS NOT NULL
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_work_tasks_task_issued_by_contact_id
        ON public.work_tasks (task_issued_by_contact_id)
    """)


def downgrade() -> None:
    # Do not silently discard issuer references or task history on downgrade.
    raise RuntimeError(
        "Refusing to downgrade Work Tasks issuer repair because it may contain "
        "backfilled operational references. Restore from backup only if rollback is required."
    )

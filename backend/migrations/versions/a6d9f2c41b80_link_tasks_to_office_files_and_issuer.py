"""Link Work Tasks to Office Files and their independent issuing contacts.

Existing tasks are preserved. Office File links are backfilled from a linked
registered DAK where possible; legacy tasks without a linked DAK remain valid.
New task creation enforces both relationships in the API.
"""
from alembic import op
import sqlalchemy as sa

revision = "a6d9f2c41b80"
down_revision = "f2b8d6c41a90"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("work_tasks", sa.Column("office_file_id", sa.Text(), nullable=True))
    op.add_column("work_tasks", sa.Column("task_issued_by_contact_id", sa.Text(), nullable=True))

    # Preserve the Office File relationship for existing DAK-linked tasks.
    op.execute("""
        UPDATE public.work_tasks wt
        SET office_file_id = dr.office_file_id
        FROM public.document_receipts dr
        WHERE wt.receipt_id::text = dr.id::text
          AND wt.office_file_id IS NULL
          AND dr.office_file_id IS NOT NULL
    """)

    # Existing DAK sender is the best available historical issuer reference.
    # It is only a backfill; new tasks explicitly select the issuing contact.
    op.execute("""
        UPDATE public.work_tasks wt
        SET task_issued_by_contact_id = dr.sender_contact_id
        FROM public.document_receipts dr
        WHERE wt.receipt_id::text = dr.id::text
          AND wt.task_issued_by_contact_id IS NULL
          AND dr.sender_contact_id IS NOT NULL
    """)

    op.create_index("ix_work_tasks_office_file_id", "work_tasks", ["office_file_id"])
    op.create_index(
        "ix_work_tasks_task_issued_by_contact_id",
        "work_tasks",
        ["task_issued_by_contact_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_work_tasks_task_issued_by_contact_id", table_name="work_tasks")
    op.drop_index("ix_work_tasks_office_file_id", table_name="work_tasks")
    op.drop_column("work_tasks", "task_issued_by_contact_id")
    op.drop_column("work_tasks", "office_file_id")

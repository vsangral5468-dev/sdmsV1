"""Generate unique Work Task numbers on the database side.

Existing task rows are preserved. New task numbers are generated atomically by
PostgreSQL so concurrent assignments cannot race or insert NULL task_number.
"""
from alembic import op

revision = "f6a2c9d41b70"
down_revision = "e8f7c2d91a40"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE SEQUENCE IF NOT EXISTS public.work_tasks_number_seq
    """)
    op.execute("""
        SELECT setval(
            'public.work_tasks_number_seq',
            COALESCE(MAX((substring(task_number FROM '([0-9]+)$'))::bigint), 0) + 1,
            false
        )
        FROM public.work_tasks
    """)
    op.execute("""
        ALTER TABLE public.work_tasks
        ALTER COLUMN task_number
        SET DEFAULT (
            'WT-' || to_char(CURRENT_DATE, 'YYYY') || '-' ||
            lpad(nextval('public.work_tasks_number_seq')::text, 6, '0')
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_work_tasks_task_number
        ON public.work_tasks (task_number)
    """)


def downgrade() -> None:
    op.execute("""
        ALTER TABLE public.work_tasks
        ALTER COLUMN task_number DROP DEFAULT
    """)
    op.execute("""
        DROP INDEX IF EXISTS public.uq_work_tasks_task_number
    """)
    # Keep the sequence: a downgrade must not destroy generated-number history.

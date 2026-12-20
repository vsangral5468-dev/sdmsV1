"""Allow explicit rejection of submitted work tasks.

The migration is additive to the status vocabulary. Existing task rows are
left unchanged; rejection is only available through the authorised review API.
"""
from alembic import op

revision = "e7a4c91d2b60"
down_revision = "d4e8a21f6c90"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("work_tasks_status_check", "work_tasks", type_="check")
    op.create_check_constraint(
        "work_tasks_status_check",
        "work_tasks",
        "status IN ('ASSIGNED', 'ACKNOWLEDGED', 'IN_PROGRESS', 'BLOCKED', "
        "'SUBMITTED', 'RETURNED', 'APPROVED', 'CLOSED', 'REJECTED')",
    )


def downgrade() -> None:
    # Refuse downgrade while rejected tasks exist; never silently rewrite history.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM public.work_tasks WHERE status = 'REJECTED') THEN
                RAISE EXCEPTION
                    'Cannot downgrade: work_tasks contains REJECTED tasks';
            END IF;
        END $$;
        """
    )
    op.drop_constraint("work_tasks_status_check", "work_tasks", type_="check")
    op.create_check_constraint(
        "work_tasks_status_check",
        "work_tasks",
        "status IN ('ASSIGNED', 'ACKNOWLEDGED', 'IN_PROGRESS', 'BLOCKED', "
        "'SUBMITTED', 'RETURNED', 'APPROVED', 'CLOSED')",
    )

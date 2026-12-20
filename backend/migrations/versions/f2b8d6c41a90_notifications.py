"""Add persistent in-app notifications for task and DAK reminders.

No operational records are modified by this migration. Notifications are
created only by application events or the scheduled worker after deployment.
"""
from alembic import op
import sqlalchemy as sa

revision = "f2b8d6c41a90"
down_revision = "e7a4c91d2b60"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("recipient_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("task_id", sa.Uuid(), sa.ForeignKey("work_tasks.id", ondelete="CASCADE"), nullable=True),
        sa.Column("receipt_id", sa.Text(), nullable=True),
        sa.Column("notification_type", sa.String(50), nullable=False),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("dedupe_key", sa.String(300), nullable=False, unique=True),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_notifications_recipient_created", "notifications", ["recipient_user_id", "created_at"])
    op.create_index("ix_notifications_recipient_unread", "notifications", ["recipient_user_id", "read_at"])
    op.create_index("ix_notifications_task", "notifications", ["task_id"])
    op.create_index("ix_notifications_receipt", "notifications", ["receipt_id"])
    op.create_index("ix_work_tasks_due_status", "work_tasks", ["due_at", "status"])
    op.create_index("ix_document_receipts_due_date", "document_receipts", ["due_date"])


def downgrade() -> None:
    op.drop_index("ix_document_receipts_due_date", table_name="document_receipts")
    op.drop_index("ix_work_tasks_due_status", table_name="work_tasks")
    op.drop_index("ix_notifications_receipt", table_name="notifications")
    op.drop_index("ix_notifications_task", table_name="notifications")
    op.drop_index("ix_notifications_recipient_unread", table_name="notifications")
    op.drop_index("ix_notifications_recipient_created", table_name="notifications")
    op.drop_table("notifications")

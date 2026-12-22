"""Add immutable task submission snapshots and attachment categories.

This migration is additive: existing task and document rows are preserved.
"""
from alembic import op
import sqlalchemy as sa

revision = "c8d4a1f7b920"
down_revision = "f6a2c9d41b70"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "work_tasks",
        sa.Column("requires_evidence", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "task_attachments",
        sa.Column("attachment_category", sa.String(length=30), nullable=False, server_default="LEGACY"),
    )
    op.create_check_constraint(
        "ck_task_attachments_category",
        "task_attachments",
        "attachment_category IN ('LEGACY', 'ADMIN_TASK', 'EMPLOYEE_WORK', 'FINAL_SUBMISSION')",
    )
    op.create_table(
        "work_task_submissions",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("task_id", sa.Uuid(), sa.ForeignKey("work_tasks.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("submission_number", sa.Integer(), nullable=False),
        sa.Column("submitted_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("completion_remarks", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("reviewed_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("review_action", sa.String(length=20), nullable=True),
        sa.Column("review_reason", sa.Text(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("task_id", "submission_number", name="uq_work_task_submission_number"),
        sa.CheckConstraint("submission_number > 0", name="ck_work_task_submission_number_positive"),
        sa.CheckConstraint(
            "review_action IS NULL OR review_action IN ('RETURNED', 'APPROVED', 'REJECTED')",
            name="ck_work_task_submission_review_action",
        ),
    )
    op.create_index(
        "ix_work_task_submissions_task_created",
        "work_task_submissions",
        ["task_id", "created_at"],
    )
    op.create_table(
        "work_task_submission_files",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("submission_id", sa.Uuid(), sa.ForeignKey("work_task_submissions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("task_attachment_id", sa.Uuid(), sa.ForeignKey("task_attachments.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("submission_id", "task_attachment_id", name="uq_submission_task_attachment"),
    )
    op.create_index("ix_work_task_submission_files_submission", "work_task_submission_files", ["submission_id"])


def downgrade() -> None:
    op.drop_index("ix_work_task_submission_files_submission", table_name="work_task_submission_files")
    op.drop_table("work_task_submission_files")
    op.drop_index("ix_work_task_submissions_task_created", table_name="work_task_submissions")
    op.drop_table("work_task_submissions")
    op.drop_constraint("ck_task_attachments_category", "task_attachments", type_="check")
    op.drop_column("task_attachments", "attachment_category")
    op.drop_column("work_tasks", "requires_evidence")

"""Add source-aware outgoing draft metadata and version content.

Revision ID: f31a8c6d920b
Revises: c8d4a1f7b920
"""
from alembic import op
import sqlalchemy as sa

revision = "f31a8c6d920b"
down_revision = "c8d4a1f7b920"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("drafts", "draft_nature", existing_type=sa.String(length=20), type_=sa.String(length=100), existing_nullable=False)
    op.add_column("drafts", sa.Column("draft_origin_type", sa.String(length=40), nullable=True))
    op.add_column("drafts", sa.Column("work_task_id", sa.Uuid(), nullable=True))
    op.add_column("draft_versions", sa.Column("content_text", sa.Text(), nullable=True))
    op.alter_column("draft_approvals", "approver_post_id", existing_type=sa.Uuid(), nullable=True)
    op.create_index("ix_drafts_work_task_id", "drafts", ["work_task_id"])
    op.create_foreign_key(
        "fk_drafts_work_task_id", "drafts", "work_tasks", ["work_task_id"], ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        "ck_drafts_origin_type",
        "drafts",
        "draft_origin_type IS NULL OR draft_origin_type IN "
        "('DAK_REPLY', 'FILE_CORRESPONDENCE', 'TASK_CORRESPONDENCE')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_drafts_origin_type", "drafts", type_="check")
    op.drop_constraint("fk_drafts_work_task_id", "drafts", type_="foreignkey")
    op.drop_index("ix_drafts_work_task_id", table_name="drafts")
    op.drop_column("draft_versions", "content_text")
    op.drop_column("drafts", "work_task_id")
    op.drop_column("drafts", "draft_origin_type")

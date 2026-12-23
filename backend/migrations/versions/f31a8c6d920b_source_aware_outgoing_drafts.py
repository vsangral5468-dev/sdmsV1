"""Add source-aware outgoing draft metadata and version content.

Revision ID: f31a8c6d920b
Revises: c8d4a1f7b920
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "f31a8c6d920b"
down_revision = "c8d4a1f7b920"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    tables = set(inspector.get_table_names(schema="public"))

    if "drafts" in tables:
        columns = {c["name"] for c in inspector.get_columns("drafts", schema="public")}
        if "draft_nature" in columns:
            op.alter_column("drafts", "draft_nature", existing_type=sa.String(length=20), type_=sa.String(length=100), existing_nullable=False)
        if "draft_origin_type" not in columns:
            op.add_column("drafts", sa.Column("draft_origin_type", sa.String(length=40), nullable=True))
        if "work_task_id" not in columns:
            op.add_column("drafts", sa.Column("work_task_id", sa.Uuid(), nullable=True))
        # Copy legacy values only when the legacy columns are present.
        if "origin_type" in columns:
            op.execute(sa.text("UPDATE public.drafts SET draft_origin_type = COALESCE(draft_origin_type, origin_type) WHERE draft_origin_type IS NULL"))
        if "linked_work_task_id" in columns:
            op.execute(sa.text("""UPDATE public.drafts SET work_task_id = COALESCE(work_task_id, CASE WHEN linked_work_task_id ~* :pattern THEN linked_work_task_id::uuid ELSE NULL END) WHERE work_task_id IS NULL""").bindparams(pattern="^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"))
        indexes = {i["name"] for i in inspector.get_indexes("drafts", schema="public")}
        if "ix_drafts_work_task_id" not in indexes:
            op.create_index("ix_drafts_work_task_id", "drafts", ["work_task_id"])
        fks = {x.get("name") for x in inspector.get_foreign_keys("drafts", schema="public")}
        if "fk_drafts_work_task_id" not in fks:
            op.create_foreign_key("fk_drafts_work_task_id", "drafts", "work_tasks", ["work_task_id"], ["id"], ondelete="SET NULL")
        checks = {x.get("name") for x in inspector.get_check_constraints("drafts", schema="public")}
        if "ck_drafts_origin_type" not in checks:
            op.create_check_constraint("ck_drafts_origin_type", "drafts", "draft_origin_type IS NULL OR draft_origin_type IN ('DAK_REPLY', 'FILE_CORRESPONDENCE', 'TASK_CORRESPONDENCE')")

    if "draft_versions" in tables:
        columns = {c["name"] for c in inspector.get_columns("draft_versions", schema="public")}
        if "content_text" not in columns:
            op.add_column("draft_versions", sa.Column("content_text", sa.Text(), nullable=True))
            source = next((name for name in ("content_plain_text", "content_html", "draft_content") if name in columns), None)
            if source:
                op.execute(sa.text(f"UPDATE public.draft_versions SET content_text = {source} WHERE content_text IS NULL"))

    if "draft_approvals" in tables:
        columns = {c["name"]: c for c in inspector.get_columns("draft_approvals", schema="public")}
        if "approver_post_id" in columns and not columns["approver_post_id"].get("nullable", True):
            op.alter_column("draft_approvals", "approver_post_id", existing_type=sa.Text(), nullable=True)


def downgrade() -> None:
    # Keep additive compatibility columns and migrated values to avoid data loss.
    pass

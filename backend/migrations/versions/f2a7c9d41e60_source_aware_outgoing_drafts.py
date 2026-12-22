"""Add source-aware outgoing draft fields and multiple Pertains To snapshots.

Revision ID: f2a7c9d41e60
Revises: e8f7c2d91a40
"""
from alembic import op
import sqlalchemy as sa

revision = "f2a7c9d41e60"
down_revision = "e8f7c2d91a40"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "drafts", "draft_nature",
        existing_type=sa.String(length=20),
        type_=sa.String(length=80),
        existing_nullable=False,
    )
    op.add_column(
        "drafts",
        sa.Column("draft_origin_type", sa.String(length=40), nullable=True),
    )
    op.add_column(
        "drafts",
        sa.Column("work_task_id", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "drafts",
        sa.Column("draft_content_required", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_index("ix_drafts_work_task_id", "drafts", ["work_task_id"])

    # Existing draft_recipients already stores recipient snapshots and optional
    # contact IDs. A dedicated join table records internal/external Pertains To
    # identities without overloading outgoing recipient semantics.
    op.create_table(
        "draft_pertains_to",
        sa.Column("id", sa.String(length=100), primary_key=True, server_default=sa.text("gen_random_uuid()::text")),
        sa.Column("draft_id", sa.String(length=100), sa.ForeignKey("drafts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("contact_id", sa.String(length=100), nullable=True),
        sa.Column("organization_unit_id", sa.String(length=100), nullable=True),
        sa.Column("identity_scope", sa.String(length=20), nullable=False),
        sa.Column("name_snapshot", sa.String(length=250), nullable=False),
        sa.Column("designation_snapshot", sa.String(length=200), nullable=True),
        sa.Column("organization_snapshot", sa.String(length=250), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("draft_id", "contact_id", name="uq_draft_pertains_contact"),
        sa.UniqueConstraint("draft_id", "organization_unit_id", name="uq_draft_pertains_unit"),
    )
    op.create_index("ix_draft_pertains_to_draft", "draft_pertains_to", ["draft_id"])

    # A single Admin queue uses a null post assignment and explicit approver user.
    op.alter_column(
        "draft_approvals", "approver_post_id",
        existing_type=sa.String(length=100),
        nullable=True,
    )


def downgrade() -> None:
    op.alter_column("draft_approvals", "approver_post_id", existing_type=sa.String(length=100), nullable=False)
    op.drop_index("ix_draft_pertains_to_draft", table_name="draft_pertains_to")
    op.drop_table("draft_pertains_to")
    op.drop_index("ix_drafts_work_task_id", table_name="drafts")
    op.drop_column("drafts", "draft_content_required")
    op.drop_column("drafts", "work_task_id")
    op.drop_column("drafts", "draft_origin_type")
    op.alter_column("drafts", "draft_nature", existing_type=sa.String(length=80), type_=sa.String(length=20), existing_nullable=False)

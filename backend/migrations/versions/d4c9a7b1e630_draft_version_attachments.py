"""Add version-scoped attachments for outgoing drafts.

Revision ID: d4c9a7b1e630
Revises: c2a7e9d4f610
"""
from alembic import op
import sqlalchemy as sa

revision = "d4c9a7b1e630"
down_revision = "c2a7e9d4f610"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "draft_version_attachments",
        sa.Column("id", sa.Text(), primary_key=True, server_default=sa.text("gen_random_uuid()::text")),
        sa.Column("draft_id", sa.Text(), nullable=False),
        sa.Column("draft_version_id", sa.Text(), nullable=False),
        sa.Column("document_asset_id", sa.Text(), nullable=False),
        sa.Column("attachment_role", sa.String(length=40), nullable=False, server_default="SUPPORTING"),
        sa.Column("display_order", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("uploaded_by_user_id", sa.Text(), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("is_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(["draft_id"], ["drafts.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["draft_version_id"], ["draft_versions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["document_asset_id"], ["document_assets.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("draft_version_id", "document_asset_id", name="uq_draft_version_asset"),
        schema="public",
    )
    op.create_index(
        "ix_draft_version_attachments_draft_version",
        "draft_version_attachments",
        ["draft_id", "draft_version_id"],
        schema="public",
    )


def downgrade() -> None:
    op.drop_index("ix_draft_version_attachments_draft_version", table_name="draft_version_attachments", schema="public")
    op.drop_table("draft_version_attachments", schema="public")

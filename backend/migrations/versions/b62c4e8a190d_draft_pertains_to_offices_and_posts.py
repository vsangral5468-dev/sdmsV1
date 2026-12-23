"""Support office and post identities in outgoing draft Pertains To.

Revision ID: b62c4e8a190d
Revises: f31a8c6d920b
"""
from alembic import op
import sqlalchemy as sa

revision = "b62c4e8a190d"
down_revision = "f31a8c6d920b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("draft_recipients", sa.Column("organization_unit_id", sa.Uuid(), nullable=True))
    op.add_column("draft_recipients", sa.Column("organization_post_id", sa.Uuid(), nullable=True))
    op.create_index("ix_draft_recipients_organization_unit_id", "draft_recipients", ["organization_unit_id"])
    op.create_index("ix_draft_recipients_organization_post_id", "draft_recipients", ["organization_post_id"])
    op.create_foreign_key(
        "fk_draft_recipients_organization_unit_id", "draft_recipients",
        "organization_units", ["organization_unit_id"], ["id"], ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_draft_recipients_organization_post_id", "draft_recipients",
        "organization_posts", ["organization_post_id"], ["id"], ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_draft_recipients_organization_post_id", "draft_recipients", type_="foreignkey")
    op.drop_constraint("fk_draft_recipients_organization_unit_id", "draft_recipients", type_="foreignkey")
    op.drop_index("ix_draft_recipients_organization_post_id", table_name="draft_recipients")
    op.drop_index("ix_draft_recipients_organization_unit_id", table_name="draft_recipients")
    op.drop_column("draft_recipients", "organization_post_id")
    op.drop_column("draft_recipients", "organization_unit_id")

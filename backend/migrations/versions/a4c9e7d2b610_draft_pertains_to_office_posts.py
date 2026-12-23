"""Support office posts as draft Pertains To identities.

Revision ID: a4c9e7d2b610
Revises: d91b7a4c2e60
"""
from alembic import op
import sqlalchemy as sa

revision = "a4c9e7d2b610"
down_revision = "d91b7a4c2e60"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "draft_pertains_to",
        sa.Column("organization_post_id", sa.String(length=100), nullable=True),
    )
    op.create_index(
        "ix_draft_pertains_to_post",
        "draft_pertains_to",
        ["organization_post_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_draft_pertains_to_post", table_name="draft_pertains_to")
    op.drop_column("draft_pertains_to", "organization_post_id")

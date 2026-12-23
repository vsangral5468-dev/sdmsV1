"""Merge the deployed legacy Drafts register lineage with current Work Tasks/Drafts.

Revision ID: f7c2a9d41e60
Revises: e1f6a9c3b802, b62c4e8a190d

The legacy clean database already contains the Drafts & Notes register migrations,
while the current feature branch adds source-aware draft columns and recipient
identity support. This merge preserves both histories and lets Alembic apply
only the missing branch to an existing database.
"""
revision = "f7c2a9d41e60"
down_revision = ("e1f6a9c3b802", "b62c4e8a190d")
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A merge revision intentionally performs no DDL. Each parent branch owns
    # its additive schema changes; this node only records their common lineage.
    pass


def downgrade() -> None:
    # Do not independently unmerge deployed schema histories.
    pass

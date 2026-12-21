"""Restore the missing merge point for the DAK/Work Tasks and Miscellaneous migration branches.

The deployed databases record this revision, while the repository was missing its
source file. This is a merge-only revision: both parent branches already contain
their own schema changes; no operational data is changed here.
"""
from alembic import op

revision = "d7e4a91c2f60"
down_revision = ("b7e4c2a91d30", "c1f6a9d83e20")
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Both parent branches are already represented by the database revision.
    pass


def downgrade() -> None:
    # Merge-only revision; no schema objects are created or removed.
    pass

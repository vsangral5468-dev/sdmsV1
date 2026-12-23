"""Merge outgoing drafts and Work Tasks migration heads.

Revision ID: d91b7a4c2e60
Revises: f2a7c9d41e60, c8d4a1f7b920
Create Date: 2026-12-23
"""
from typing import Sequence, Union

from alembic import op

revision: str = "d91b7a4c2e60"
down_revision: Union[str, Sequence[str], None] = ("f2a7c9d41e60", "c8d4a1f7b920")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # This revision intentionally merges the two existing schema branches.
    pass


def downgrade() -> None:
    # Merge revisions have no independent schema changes.
    pass

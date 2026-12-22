"""Allow the office to enter the correspondence communication date manually.

Revision ID: c2a7e9d4f610
Revises: b8e6c3d1a902
"""
from alembic import op
import sqlalchemy as sa

revision = "c2a7e9d4f610"
down_revision = "b8e6c3d1a902"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing dates are retained. New approved drafts enter the register with
    # a blank date until an authorized user enters the official date.
    op.alter_column(
        "draft_dispatch_register",
        "communication_date",
        existing_type=sa.Date(),
        nullable=True,
    )


def downgrade() -> None:
    # Do not force a NOT NULL constraint on potentially unentered manual dates.
    pass

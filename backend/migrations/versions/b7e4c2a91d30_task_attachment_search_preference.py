"""Add per-attachment search indexing preference for Work Tasks."""
from alembic import op
import sqlalchemy as sa

revision = "b7e4c2a91d30"
down_revision = "a6d9f2c41b80"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "central_documents",
        sa.Column("index_in_search", sa.Boolean(), nullable=False, server_default=sa.true()),
    )


def downgrade() -> None:
    op.drop_column("central_documents", "index_in_search")

"""Add Pertains To identity and document-to-office-file linkage."""
from alembic import op
import sqlalchemy as sa

revision = "c9d7e4a12f60"
down_revision = "bbe51847fa6e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Additive nullable fields only; historical test data is not backfilled.
    op.add_column("office_files", sa.Column("pertains_to_type", sa.String(20), nullable=True))
    op.add_column("office_files", sa.Column("pertains_to_unit_id", sa.Text(), nullable=True))
    op.add_column("document_assets", sa.Column("office_file_id", sa.Text(), nullable=True))
    op.add_column("document_assets", sa.Column("pertains_to_type", sa.String(20), nullable=True))
    op.add_column("document_assets", sa.Column("pertains_to_name_snapshot", sa.String(255), nullable=True))
    op.add_column("document_assets", sa.Column("pertains_to_rank_snapshot", sa.String(255), nullable=True))
    op.add_column("document_assets", sa.Column("pertains_to_org_snapshot", sa.String(255), nullable=True))
    op.create_index("ix_document_assets_office_file_id", "document_assets", ["office_file_id"])
    op.create_index("ix_office_files_pertains_to_contact_id", "office_files", ["pertains_to_contact_id"])
    op.create_index("ix_office_files_pertains_to_unit_id", "office_files", ["pertains_to_unit_id"])


def downgrade() -> None:
    op.drop_index("ix_office_files_pertains_to_unit_id", table_name="office_files")
    op.drop_index("ix_office_files_pertains_to_contact_id", table_name="office_files")
    op.drop_index("ix_document_assets_office_file_id", table_name="document_assets")
    op.drop_column("document_assets", "pertains_to_org_snapshot")
    op.drop_column("document_assets", "pertains_to_rank_snapshot")
    op.drop_column("document_assets", "pertains_to_name_snapshot")
    op.drop_column("document_assets", "pertains_to_type")
    op.drop_column("document_assets", "office_file_id")
    op.drop_column("office_files", "pertains_to_unit_id")
    op.drop_column("office_files", "pertains_to_type")

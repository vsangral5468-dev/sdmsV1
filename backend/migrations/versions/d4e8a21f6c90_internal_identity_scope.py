"""Add internal identity scope and sender-office support."""
from alembic import op
import sqlalchemy as sa

revision = "d4e8a21f6c90"
down_revision = "c9d7e4a12f60"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("contacts", sa.Column("identity_scope", sa.String(20), nullable=False, server_default="EXTERNAL"))
    op.add_column("contacts", sa.Column("organization_unit_id", sa.Text(), nullable=True))
    op.create_index("ix_contacts_identity_scope", "contacts", ["identity_scope"])
    op.create_index("ix_contacts_organization_unit_id", "contacts", ["organization_unit_id"])
    op.add_column("document_receipts", sa.Column("sender_identity_type", sa.String(20), nullable=True))
    op.add_column("document_receipts", sa.Column("sender_unit_id", sa.Text(), nullable=True))
    op.create_index("ix_document_receipts_sender_unit_id", "document_receipts", ["sender_unit_id"])


def downgrade() -> None:
    op.drop_index("ix_document_receipts_sender_unit_id", table_name="document_receipts")
    op.drop_column("document_receipts", "sender_unit_id")
    op.drop_column("document_receipts", "sender_identity_type")
    op.drop_index("ix_contacts_organization_unit_id", table_name="contacts")
    op.drop_index("ix_contacts_identity_scope", table_name="contacts")
    op.drop_column("contacts", "organization_unit_id")
    op.drop_column("contacts", "identity_scope")

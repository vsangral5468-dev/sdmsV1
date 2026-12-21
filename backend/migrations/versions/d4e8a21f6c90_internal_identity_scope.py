"""Add internal identity scope and sender-office support.

The clean-install baseline already contains these nullable/defaulted fields.
Guarded DDL keeps upgrades compatible with older partial schema snapshots.
"""
from alembic import op

revision = "d4e8a21f6c90"
down_revision = "c9d7e4a12f60"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE public.contacts ADD COLUMN IF NOT EXISTS identity_scope varchar(20) NOT NULL DEFAULT 'EXTERNAL'")
    op.execute("ALTER TABLE public.contacts ADD COLUMN IF NOT EXISTS organization_unit_id text")
    op.execute("CREATE INDEX IF NOT EXISTS ix_contacts_identity_scope ON public.contacts (identity_scope)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_contacts_organization_unit_id ON public.contacts (organization_unit_id)")
    op.execute("ALTER TABLE public.document_receipts ADD COLUMN IF NOT EXISTS sender_identity_type varchar(20)")
    op.execute("ALTER TABLE public.document_receipts ADD COLUMN IF NOT EXISTS sender_unit_id text")
    op.execute("CREATE INDEX IF NOT EXISTS ix_document_receipts_sender_unit_id ON public.document_receipts (sender_unit_id)")


def downgrade() -> None:
    # These fields are part of the foundational operational schema and must
    # not be removed when rolling back a later migration revision.
    pass

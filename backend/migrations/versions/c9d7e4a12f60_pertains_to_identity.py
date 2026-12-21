"""Add Pertains To identity and document-to-office-file linkage.

The clean-install baseline already contains these nullable fields. Guarded DDL
also supports databases created from earlier partial schema snapshots.
"""
from alembic import op

revision = "c9d7e4a12f60"
down_revision = "bbe51847fa6e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE public.office_files ADD COLUMN IF NOT EXISTS pertains_to_type varchar(20)")
    op.execute("ALTER TABLE public.office_files ADD COLUMN IF NOT EXISTS pertains_to_unit_id text")
    op.execute("ALTER TABLE public.document_assets ADD COLUMN IF NOT EXISTS office_file_id text")
    op.execute("ALTER TABLE public.document_assets ADD COLUMN IF NOT EXISTS pertains_to_type varchar(20)")
    op.execute("ALTER TABLE public.document_assets ADD COLUMN IF NOT EXISTS pertains_to_name_snapshot varchar(255)")
    op.execute("ALTER TABLE public.document_assets ADD COLUMN IF NOT EXISTS pertains_to_rank_snapshot varchar(255)")
    op.execute("ALTER TABLE public.document_assets ADD COLUMN IF NOT EXISTS pertains_to_org_snapshot varchar(255)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_document_assets_office_file_id ON public.document_assets (office_file_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_office_files_pertains_to_contact_id ON public.office_files (pertains_to_contact_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_office_files_pertains_to_unit_id ON public.office_files (pertains_to_unit_id)")


def downgrade() -> None:
    # These fields are part of the foundational operational schema and must
    # not be removed when rolling back a later migration revision.
    pass

"""Support office and post identities in outgoing draft Pertains To.

Revision ID: b62c4e8a190d
Revises: f31a8c6d920b
"""
from alembic import op

revision = "b62c4e8a190d"
down_revision = "f31a8c6d920b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Older deployed Drafts databases have draft_pertains_to but predate the
    # current draft_recipients table. Create the current base shape if absent;
    # fresh databases already have it from schema_baseline.sql.
    op.execute("""
        CREATE TABLE IF NOT EXISTS public.draft_recipients (
            id text DEFAULT gen_random_uuid()::text NOT NULL PRIMARY KEY,
            draft_id text NOT NULL,
            recipient_order integer NOT NULL DEFAULT 1,
            recipient_type_id text NULL,
            contact_id text NULL,
            organization_id text NULL,
            recipient_name_snapshot varchar(200) NOT NULL,
            designation_snapshot varchar(200) NULL,
            address_snapshot text NULL,
            email_snapshot varchar(254) NULL,
            mobile_snapshot varchar(30) NULL,
            recipient_role varchar(20) NOT NULL DEFAULT 'TO'
        )
    """)
    op.execute("""
        ALTER TABLE public.draft_recipients
          ADD COLUMN IF NOT EXISTS organization_unit_id text NULL,
          ADD COLUMN IF NOT EXISTS organization_post_id uuid NULL
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_draft_recipients_organization_unit_id
          ON public.draft_recipients (organization_unit_id)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_draft_recipients_organization_post_id
          ON public.draft_recipients (organization_post_id)
    """)
    op.execute("""
        DO $$
        BEGIN
          IF NOT EXISTS (
            SELECT 1 FROM pg_constraint WHERE conname = 'fk_draft_recipients_organization_unit_id'
          ) THEN
            ALTER TABLE public.draft_recipients
              ADD CONSTRAINT fk_draft_recipients_organization_unit_id
              FOREIGN KEY (organization_unit_id) REFERENCES public.organization_units(id)
              ON DELETE SET NULL;
          END IF;
          IF NOT EXISTS (
            SELECT 1 FROM pg_constraint WHERE conname = 'fk_draft_recipients_organization_post_id'
          ) THEN
            ALTER TABLE public.draft_recipients
              ADD CONSTRAINT fk_draft_recipients_organization_post_id
              FOREIGN KEY (organization_post_id) REFERENCES public.organization_posts(id)
              ON DELETE SET NULL;
          END IF;
        END $$;
    """)


def downgrade() -> None:
    # Additive compatibility migration: preserve recipient data on downgrade.
    pass

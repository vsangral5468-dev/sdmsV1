"""Bridge legacy draft_pertains_to rows into the current draft_recipients model.

Revision ID: a9d4c7e2f610
Revises: f7c2a9d41e60

Existing clean databases created by the earlier Drafts branch have
draft_pertains_to but not draft_recipients. Fresh databases already have
draft_recipients from schema_baseline.sql. This migration handles both shapes
without dropping or rewriting the legacy table.
"""
from alembic import op
import sqlalchemy as sa

revision = "a9d4c7e2f610"
down_revision = "f7c2a9d41e60"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS public.draft_recipients (
            id text DEFAULT gen_random_uuid()::text NOT NULL PRIMARY KEY,
            draft_id text NOT NULL,
            recipient_order integer NOT NULL DEFAULT 1,
            recipient_type_id text NULL,
            contact_id text NULL,
            organization_id text NULL,
            organization_unit_id text NULL,
            organization_post_id uuid NULL,
            recipient_name_snapshot varchar(200) NOT NULL,
            designation_snapshot varchar(200) NULL,
            address_snapshot text NULL,
            email_snapshot varchar(254) NULL,
            mobile_snapshot varchar(30) NULL,
            recipient_role varchar(20) NOT NULL DEFAULT 'TO'
        )
    """)
    # Add the current identity columns on databases where draft_recipients
    # came from the older baseline but did not yet have office/post identities.
    op.execute("""
        ALTER TABLE public.draft_recipients
          ADD COLUMN IF NOT EXISTS organization_unit_id text NULL,
          ADD COLUMN IF NOT EXISTS organization_post_id uuid NULL
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_draft_recipients_draft_id
          ON public.draft_recipients (draft_id)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_draft_recipients_contact_id
          ON public.draft_recipients (contact_id)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_draft_recipients_organization_unit_id
          ON public.draft_recipients (organization_unit_id)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_draft_recipients_organization_post_id
          ON public.draft_recipients (organization_post_id)
    """)

    # Preserve legacy Pertains To snapshots. Existing records are currently
    # empty in the inspected clean DB, but this also safely handles populated DBs.
    op.execute("""
        DO $$
        BEGIN
          IF to_regclass('public.draft_pertains_to') IS NOT NULL THEN
            INSERT INTO public.draft_recipients (
              id, draft_id, recipient_order, contact_id,
              recipient_name_snapshot, designation_snapshot,
              address_snapshot, recipient_role
            )
            SELECT
              p.id::text,
              p.draft_id::text,
              row_number() OVER (PARTITION BY p.draft_id ORDER BY p.created_at, p.id)::integer,
              p.contact_id::text,
              COALESCE(NULLIF(p.contact_name_snapshot, ''), 'Legacy recipient'),
              p.designation_snapshot,
              NULL,
              'TO'
            FROM public.draft_pertains_to p
            WHERE NOT EXISTS (
              SELECT 1 FROM public.draft_recipients r
              WHERE r.id::text = p.id::text
            )
            ON CONFLICT DO NOTHING;
          END IF;
        END $$;
    """)


def downgrade() -> None:
    # Keep the recipient rows and legacy snapshots; deleting either would lose
    # correspondence history. The bridge is intentionally forward-only.
    pass

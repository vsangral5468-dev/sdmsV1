"""Add source-aware outgoing draft metadata and version content.

Revision ID: f31a8c6d920b
Revises: c8d4a1f7b920

Uses PostgreSQL catalog guards so offline Alembic SQL generation and online
upgrades share the same migration path.
"""
from alembic import op

revision = "f31a8c6d920b"
down_revision = "c8d4a1f7b920"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE public.drafts
          ALTER COLUMN draft_nature TYPE varchar(100),
          ADD COLUMN IF NOT EXISTS draft_origin_type varchar(40),
          ADD COLUMN IF NOT EXISTS work_task_id uuid
    """)
    op.execute("""
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM information_schema.columns
                     WHERE table_schema='public' AND table_name='drafts' AND column_name='origin_type') THEN
            EXECUTE 'UPDATE public.drafts SET draft_origin_type = COALESCE(draft_origin_type, origin_type) WHERE draft_origin_type IS NULL';
          END IF;
          IF EXISTS (SELECT 1 FROM information_schema.columns
                     WHERE table_schema='public' AND table_name='drafts' AND column_name='linked_work_task_id') THEN
            EXECUTE $sql$
              UPDATE public.drafts
              SET work_task_id = COALESCE(work_task_id,
                CASE WHEN linked_work_task_id ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
                     THEN linked_work_task_id::uuid ELSE NULL END)
              WHERE work_task_id IS NULL
            $sql$;
          END IF;
        END $$;
    """)
    op.execute("""
        ALTER TABLE public.draft_versions
          ADD COLUMN IF NOT EXISTS content_text text
    """)
    op.execute("""
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM information_schema.columns
                     WHERE table_schema='public' AND table_name='draft_versions' AND column_name='content_plain_text') THEN
            EXECUTE 'UPDATE public.draft_versions SET content_text = COALESCE(content_text, content_plain_text) WHERE content_text IS NULL';
          ELSIF EXISTS (SELECT 1 FROM information_schema.columns
                        WHERE table_schema='public' AND table_name='draft_versions' AND column_name='draft_content') THEN
            EXECUTE 'UPDATE public.draft_versions SET content_text = COALESCE(content_text, draft_content) WHERE content_text IS NULL';
          END IF;
        END $$;
    """)
    op.execute("""
        ALTER TABLE public.draft_approvals
          ALTER COLUMN approver_post_id DROP NOT NULL
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_drafts_work_task_id
          ON public.drafts (work_task_id)
    """)
    op.execute("""
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_constraint
                         WHERE conname='fk_drafts_work_task_id'
                           AND conrelid='public.drafts'::regclass) THEN
            ALTER TABLE public.drafts ADD CONSTRAINT fk_drafts_work_task_id
              FOREIGN KEY (work_task_id) REFERENCES public.work_tasks(id) ON DELETE SET NULL;
          END IF;
          IF NOT EXISTS (SELECT 1 FROM pg_constraint
                         WHERE conname='ck_drafts_origin_type'
                           AND conrelid='public.drafts'::regclass) THEN
            ALTER TABLE public.drafts ADD CONSTRAINT ck_drafts_origin_type
              CHECK (draft_origin_type IS NULL OR draft_origin_type IN
                ('DAK_REPLY', 'FILE_CORRESPONDENCE', 'TASK_CORRESPONDENCE'));
          END IF;
        END $$;
    """)


def downgrade() -> None:
    # Keep migrated values and additive columns to avoid data loss.
    pass

"""Backfill approved and already-dispatched drafts into correspondence register.

Revision ID: f4c8d2a91b70
Revises: d91b7a4c2e60
"""
from alembic import op

revision = "f4c8d2a91b70"
down_revision = "d91b7a4c2e60"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The register must include drafts that were approved before this feature
    # was deployed, not only drafts approved after deployment.
    op.execute("""
        WITH source_rows AS (
            SELECT
                d.id AS draft_id,
                d.subject,
                d.reference_number,
                COALESCE(NULLIF(btrim(regexp_replace(
                    upper(COALESCE(ct.code, ct.type_name, 'CORR')),
                    '[^A-Z0-9]+', '-', 'g'
                ), '-'), ''), 'CORR') AS prefix,
                EXTRACT(YEAR FROM COALESCE(d.updated_at, d.created_at, now()))::integer AS year_no,
                COALESCE(d.updated_at::date, d.created_at::date, CURRENT_DATE) AS communication_date,
                r.diary_received_date AS received_date,
                dm.mode_name AS received_mode,
                COALESCE(r.created_for_user_id::text, wt.assigned_to_user_id::text) AS assigned_to_user_id,
                r.letter_reference_number,
                f.file_number,
                f.file_title,
                f.previous_reference,
                dp.id AS dispatch_id,
                dp.disposed_by_user_id,
                dp.disposed_date
            FROM public.drafts d
            LEFT JOIN public.communication_types ct ON ct.id::text=d.communication_type_id::text
            LEFT JOIN public.document_receipts r ON r.id::text=d.source_receipt_id::text
            LEFT JOIN public.delivery_modes dm ON dm.id::text=r.delivery_mode_id::text
            LEFT JOIN public.work_tasks wt ON wt.id::text=d.linked_work_task_id::text
            LEFT JOIN public.office_files f ON f.id::text=d.office_file_id::text
            LEFT JOIN LATERAL (
                SELECT x.id, x.disposed_by_user_id, x.disposed_date
                FROM public.dispatches x
                WHERE x.draft_id::text=d.id::text AND x.is_deleted=false
                ORDER BY x.dispatched_at DESC NULLS LAST
                LIMIT 1
            ) dp ON true
            WHERE d.draft_status IN ('APPROVED', 'DISPATCHED')
              AND NOT EXISTS (
                  SELECT 1 FROM public.draft_dispatch_register rr
                  WHERE rr.draft_id::text=d.id::text
              )
        ),
        numbered AS (
            SELECT s.*,
                COALESCE((
                    SELECT MAX(split_part(rr.communication_number, '/', 3)::bigint)
                    FROM public.draft_dispatch_register rr
                    WHERE rr.communication_number LIKE s.prefix || '/' || s.year_no::text || '/%'
                ), 0)
                + ROW_NUMBER() OVER (
                    PARTITION BY s.prefix, s.year_no
                    ORDER BY s.communication_date, s.draft_id
                ) AS sequence_no
            FROM source_rows s
        )
        INSERT INTO public.draft_dispatch_register
        (draft_id, dispatch_id, communication_number, communication_date,
         received_mode, received_date, subject_snapshot, assigned_to_user_id,
         disposed_by_user_id, file_name_snapshot, disposed_date, reference_no,
         previous_reference_no, created_at, updated_at)
        SELECT
            n.draft_id,
            n.dispatch_id,
            n.prefix || '/' || n.year_no::text || '/' || lpad(n.sequence_no::text, 6, '0'),
            n.communication_date,
            n.received_mode,
            n.received_date,
            n.subject,
            n.assigned_to_user_id,
            n.disposed_by_user_id,
            NULLIF(concat_ws(' — ', n.file_number, n.file_title), ''),
            n.disposed_date,
            COALESCE(n.letter_reference_number, n.reference_number),
            n.previous_reference,
            now(),
            now()
        FROM numbered n
        ON CONFLICT (draft_id) DO NOTHING
    """)


def downgrade() -> None:
    # Keep register rows: they may have been edited after the backfill.
    pass

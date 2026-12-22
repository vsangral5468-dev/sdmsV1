"""Add file-first draft origin, Pertains To, and complete dispatch register metadata.

Revision ID: d91b7a4c2e60
Revises: c8d4a1f7b920
"""
from alembic import op
import sqlalchemy as sa

revision = "d91b7a4c2e60"
down_revision = "c8d4a1f7b920"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("drafts", "draft_nature", existing_type=sa.String(length=20), type_=sa.String(length=50), existing_nullable=False)
    op.alter_column("draft_approvals", "approver_post_id", existing_type=sa.Text(), nullable=True)
    op.add_column("drafts", sa.Column("origin_type", sa.String(40), nullable=True))
    op.add_column("drafts", sa.Column("linked_work_task_id", sa.Text(), nullable=True))
    op.execute("""
        UPDATE public.drafts
        SET origin_type = CASE
            WHEN reference_type = 'DAK_RECEIPT' THEN 'DAK_REPLY'
            WHEN reference_type = 'OFFICE_FILE' THEN 'FILE_CORRESPONDENCE'
            ELSE 'OTHER_FILE_CORRESPONDENCE'
        END
        WHERE origin_type IS NULL
    """)
    op.create_index("ix_drafts_linked_work_task_id", "drafts", ["linked_work_task_id"])

    op.create_table(
        "draft_pertains_to",
        sa.Column("id", sa.Text(), primary_key=True, server_default=sa.text("gen_random_uuid()::text")),
        sa.Column("draft_id", sa.Text(), nullable=False),
        sa.Column("contact_id", sa.Text(), nullable=False),
        sa.Column("identity_scope", sa.String(20), nullable=False),
        sa.Column("contact_name_snapshot", sa.String(200), nullable=False),
        sa.Column("designation_snapshot", sa.String(200)),
        sa.Column("organization_snapshot", sa.String(250)),
        sa.Column("created_by_user_id", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("draft_id", "contact_id", name="uq_draft_pertains_to_contact"),
    )
    op.create_index("ix_draft_pertains_to_draft_id", "draft_pertains_to", ["draft_id"])

    op.add_column("dispatches", sa.Column("communication_number", sa.String(150)))
    op.add_column("dispatches", sa.Column("communication_date", sa.Date()))
    op.add_column("dispatches", sa.Column("received_mode", sa.String(100)))
    op.add_column("dispatches", sa.Column("received_date", sa.Date()))
    op.add_column("dispatches", sa.Column("assigned_to_user_id", sa.Text()))
    op.add_column("dispatches", sa.Column("disposed_by_user_id", sa.Text()))
    op.add_column("dispatches", sa.Column("disposed_date", sa.Date()))
    op.add_column("dispatches", sa.Column("previous_reference_no", sa.String(250)))
    op.add_column("dispatches", sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("dispatches", sa.Column("deleted_at", sa.DateTime(timezone=True)))
    op.add_column("dispatches", sa.Column("deleted_by_user_id", sa.Text()))
    op.create_index("ix_dispatches_register_active", "dispatches", ["is_deleted", "dispatched_at"])

    op.create_table(
        "draft_dispatch_register",
        sa.Column("id", sa.Text(), primary_key=True, server_default=sa.text("gen_random_uuid()::text")),
        sa.Column("draft_id", sa.Text(), nullable=False, unique=True),
        sa.Column("dispatch_id", sa.Text()),
        sa.Column("dispatch_id", sa.Text()),
        sa.Column("communication_number", sa.String(150), nullable=False),
        sa.Column("communication_date", sa.Date(), nullable=False),
        sa.Column("received_mode", sa.String(100)),
        sa.Column("received_date", sa.Date()),
        sa.Column("subject_snapshot", sa.Text()),
        sa.Column("assigned_to_user_id", sa.Text()),
        sa.Column("disposed_by_user_id", sa.Text()),
        sa.Column("file_name_snapshot", sa.String(500)),
        sa.Column("disposed_date", sa.Date()),
        sa.Column("remarks", sa.Text()),
        sa.Column("reference_no", sa.String(250)),
        sa.Column("previous_reference_no", sa.String(250)),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.Column("deleted_by_user_id", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_draft_dispatch_register_active", "draft_dispatch_register", ["is_deleted", "communication_date"])


    op.execute("""
        INSERT INTO public.app_permissions (permission_code, permission_name, description, is_active)
        SELECT v.code, v.name, v.description, true
        FROM (VALUES
            ('dispatch.update', 'Update Dispatch Register', 'Edit dispatch register metadata and remarks.'),
            ('dispatch.delete', 'Delete Dispatch Register Entry', 'Soft-delete a dispatch register entry while retaining audit history.')
        ) AS v(code, name, description)
        WHERE NOT EXISTS (
            SELECT 1 FROM public.app_permissions p WHERE p.permission_code=v.code
        )
    """)
    op.execute("""
        INSERT INTO public.role_permissions (role_id, permission_id)
        SELECT r.id, p.id
        FROM public.app_roles r
        CROSS JOIN public.app_permissions p
        WHERE upper(r.role_code) IN ('ADMIN', 'SYSTEM_ADMIN', 'SUPER_ADMIN')
          AND p.permission_code IN ('dispatch.update', 'dispatch.delete')
          AND NOT EXISTS (
              SELECT 1 FROM public.role_permissions rp
              WHERE rp.role_id=r.id AND rp.permission_id=p.id
          )
    """)



def downgrade() -> None:
    op.alter_column("draft_approvals", "approver_post_id", existing_type=sa.Text(), nullable=False)
    op.alter_column("drafts", "draft_nature", existing_type=sa.String(length=50), type_=sa.String(length=20), existing_nullable=False)
    op.drop_index("ix_draft_dispatch_register_active", table_name="draft_dispatch_register")
    op.drop_table("draft_dispatch_register")
    op.drop_index("ix_dispatches_register_active", table_name="dispatches")
    for column in ("deleted_by_user_id", "deleted_at", "is_deleted", "previous_reference_no",
                   "disposed_date", "disposed_by_user_id", "assigned_to_user_id",
                   "received_date", "received_mode", "communication_date", "communication_number"):
        op.drop_column("dispatches", column)
    op.drop_index("ix_draft_pertains_to_draft_id", table_name="draft_pertains_to")
    op.drop_table("draft_pertains_to")
    op.drop_index("ix_drafts_linked_work_task_id", table_name="drafts")
    op.drop_column("drafts", "linked_work_task_id")
    op.drop_column("drafts", "origin_type")

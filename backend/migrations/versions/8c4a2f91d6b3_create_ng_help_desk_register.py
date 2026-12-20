"""Create NG Help Desk register.

Revision ID: 8c4a2f91d6b3
Revises: f2b8d6c41a90
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "8c4a2f91d6b3"
down_revision = "f2b8d6c41a90"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ng_help_desk_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("serial_no", sa.BigInteger(), sa.Identity(always=True), nullable=False, unique=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("office_name", sa.String(length=500), nullable=False),
        sa.Column("purpose", sa.String(length=30), nullable=False),
        sa.Column("response", sa.String(length=30), nullable=False),
        sa.Column("remarks", sa.Text(), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("public.users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "(purpose = 'Query' AND response IN ('Satisfied','Forward')) OR "
            "(purpose = 'Troubleshoot' AND response IN ('Solved','Not Solved')) OR "
            "(purpose = 'Configure' AND response IN ('Complete','Pending')) OR "
            "(purpose = 'Request' AND response IN ('Approved','Pending')) OR "
            "(purpose = 'Other' AND response = 'Other')",
            name="ck_ng_help_desk_purpose_response",
        ),
        schema="public",
    )
    op.create_index("ix_ng_help_desk_occurred_at", "ng_help_desk_records", ["occurred_at"], schema="public")


def downgrade() -> None:
    op.drop_index("ix_ng_help_desk_occurred_at", table_name="ng_help_desk_records", schema="public")
    op.drop_table("ng_help_desk_records", schema="public")

"""Create Requested Data Records register and custom dropdown options.

Revision ID: b7d31e8a4c92
Revises: 8c4a2f91d6b3
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "b7d31e8a4c92"
down_revision = "8c4a2f91d6b3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "requested_data_options",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("category", sa.String(30), nullable=False),
        sa.Column("value", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("category IN ('data_type','device_name')", name="ck_requested_data_option_category"),
        schema="public",
    )
    op.execute("""
        CREATE UNIQUE INDEX uq_requested_data_options_category_value
        ON public.requested_data_options (category, lower(value))
    """)
    op.create_table(
        "requested_data_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("serial_no", sa.BigInteger(), sa.Identity(always=True), nullable=False, unique=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("identifier_type", sa.String(30), nullable=False),
        sa.Column("identifier_detail", sa.String(50), nullable=False),
        sa.Column("identifier_value", sa.String(1000), nullable=False),
        sa.Column("device_name", sa.String(100), nullable=True),
        sa.Column("data_type", sa.String(100), nullable=False),
        sa.Column("tsp", sa.String(30), nullable=False),
        sa.Column("date_from", sa.Date(), nullable=False),
        sa.Column("date_to", sa.Date(), nullable=False),
        sa.Column("received_date", sa.Date(), nullable=True),
        sa.Column("request_id", sa.String(150), nullable=True),
        sa.Column("originator", sa.String(250), nullable=True),
        sa.Column("person_name", sa.String(250), nullable=True),
        sa.Column("remarks", sa.Text(), nullable=True),
        sa.Column("action_status", sa.String(20), nullable=False, server_default="Pending"),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("public.users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("identifier_type IN ('Number','IP','MAC','Cell ID')", name="ck_requested_data_identifier_type"),
        sa.CheckConstraint("tsp IN ('Airtel','Jio','VI','BSNL')", name="ck_requested_data_tsp"),
        sa.CheckConstraint("action_status IN ('Submitted','Pending')", name="ck_requested_data_action"),
        sa.CheckConstraint("date_from <= date_to", name="ck_requested_data_statement_dates"),
        schema="public",
    )
    op.create_index("ix_requested_data_requested_at", "requested_data_records", ["requested_at"], schema="public")
    op.create_index("ix_requested_data_statement_dates", "requested_data_records", ["date_from", "date_to"], schema="public")
    op.execute("""
        INSERT INTO public.requested_data_options (category, value)
        VALUES ('data_type','CAF'), ('data_type','IPDR'), ('data_type','SDR'),
               ('data_type','CDR'), ('data_type','Tower Dump')
        ON CONFLICT DO NOTHING
    """)


def downgrade() -> None:
    op.drop_index("ix_requested_data_statement_dates", table_name="requested_data_records", schema="public")
    op.drop_index("ix_requested_data_requested_at", table_name="requested_data_records", schema="public")
    op.drop_table("requested_data_records", schema="public")
    op.execute("DROP INDEX IF EXISTS public.uq_requested_data_options_category_value")
    op.drop_table("requested_data_options", schema="public")

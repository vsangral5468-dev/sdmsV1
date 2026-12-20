"""Create dynamic Miscellaneous Tables module.

Revision ID: c1f6a9d83e20
Revises: b7d31e8a4c92
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "c1f6a9d83e20"
down_revision = "b7d31e8a4c92"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "misc_categories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("public.users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        schema="public",
    )
    op.create_index("uq_misc_categories_name_active", "misc_categories", [sa.text("lower(name)")], unique=True, postgresql_where=sa.text("deleted_at IS NULL"), schema="public")
    op.create_table(
        "misc_subcategories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("public.misc_categories.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("public.users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        schema="public",
    )
    op.create_index("uq_misc_subcategories_category_name_active", "misc_subcategories", ["category_id", sa.text("lower(name)")], unique=True, postgresql_where=sa.text("deleted_at IS NULL"), schema="public")
    op.create_table(
        "misc_tables",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("public.misc_categories.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("subcategory_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("public.misc_subcategories.id", ondelete="RESTRICT")),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("public.users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        schema="public",
    )
    op.create_index("ix_misc_tables_category", "misc_tables", ["category_id", "subcategory_id"], schema="public")
    op.create_table(
        "misc_table_columns",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("table_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("public.misc_tables.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("data_type", sa.String(20), nullable=False, server_default="text"),
        sa.Column("options", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("data_type IN ('text','number','date','datetime','dropdown')", name="ck_misc_column_type"),
        schema="public",
    )
    op.create_index("ix_misc_columns_table_position", "misc_table_columns", ["table_id", "position"], schema="public")
    op.create_table(
        "misc_table_rows",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("table_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("public.misc_tables.id", ondelete="CASCADE"), nullable=False),
        sa.Column("serial_no", sa.BigInteger(), sa.Identity(always=True), nullable=False, unique=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("public.users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        schema="public",
    )
    op.create_index("ix_misc_rows_table_created", "misc_table_rows", ["table_id", "created_at"], schema="public")
    op.create_table(
        "misc_table_cells",
        sa.Column("row_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("public.misc_table_rows.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("column_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("public.misc_table_columns.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("value", sa.Text()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        schema="public",
    )
    op.create_table(
        "misc_table_attachments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("row_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("public.misc_table_rows.id", ondelete="CASCADE"), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("storage_path", sa.String(1000), nullable=False),
        sa.Column("mime_type", sa.String(150), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("uploaded_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("public.users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        schema="public",
    )
    op.create_index("ix_misc_attachments_row", "misc_table_attachments", ["row_id"], schema="public")


def downgrade() -> None:
    op.drop_index("ix_misc_attachments_row", table_name="misc_table_attachments", schema="public")
    op.drop_table("misc_table_attachments", schema="public")
    op.drop_table("misc_table_cells", schema="public")
    op.drop_index("ix_misc_rows_table_created", table_name="misc_table_rows", schema="public")
    op.drop_table("misc_table_rows", schema="public")
    op.drop_index("ix_misc_columns_table_position", table_name="misc_table_columns", schema="public")
    op.drop_table("misc_table_columns", schema="public")
    op.drop_index("ix_misc_tables_category", table_name="misc_tables", schema="public")
    op.drop_table("misc_tables", schema="public")
    op.drop_index("uq_misc_subcategories_category_name_active", table_name="misc_subcategories", schema="public")
    op.drop_table("misc_subcategories", schema="public")
    op.drop_index("uq_misc_categories_name_active", table_name="misc_categories", schema="public")
    op.drop_table("misc_categories", schema="public")

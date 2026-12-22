"""Create the complete SmartDMS operational schema on a clean database.

Revision ID: bbe51847fa6e
Revises:
"""
from pathlib import Path

from alembic import op
import sqlalchemy as sa


revision = "bbe51847fa6e"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The former migration created only a small document-management prototype
    # schema. The application now depends on the operational DAK/office-file/
    # drafts/notes/work-task schema. Keep its DDL in a versioned SQL companion
    # file so clean installs and deployed databases share the same baseline.
    schema_path = Path(__file__).resolve().parents[1] / "schema_baseline.sql"
    schema_sql = schema_path.read_text(encoding="utf-8")
    # pg_dump emits semicolon-delimited object metadata in ``-- Name:``
    # comments. Remove those whole comment lines before splitting statements;
    # otherwise fragments such as ``Type: EXTENSION`` are sent to PostgreSQL.
    schema_sql = "\n".join(
        line for line in schema_sql.splitlines()
        if not line.lstrip().startswith("-- Name:")
    )
    statements = schema_sql.split(";")
    for statement in statements:
        if statement.strip():
            op.execute(statement)

    # Retain the original generic document registry tables for compatibility.
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("entity_type", sa.String(length=80), nullable=False),
        sa.Column("entity_id", sa.String(length=100), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_events_created", "audit_events", ["created_at"])
    op.create_index("ix_audit_events_entity", "audit_events", ["entity_type", "entity_id"])

    op.create_table(
        "documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("registry_number", sa.String(length=100), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("classification", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("department_id", sa.Uuid(), nullable=True),
        sa.Column("current_version_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("registry_number"),
    )
    op.create_index("ix_documents_department", "documents", ["department_id"])
    op.create_index("ix_documents_status_created", "documents", ["status", "created_at"])

    op.create_table(
        "document_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("stored_path", sa.String(length=1000), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("uploaded_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("document_id", "version_number", name="uq_document_version_number"),
    )
    op.create_index("ix_document_versions_document", "document_versions", ["document_id"])


def downgrade() -> None:
    # This revision is the data-bearing foundation for the whole application.
    # A blanket downgrade would drop operational DAK, file, draft and task data.
    raise RuntimeError(
        "Refusing to downgrade the SmartDMS foundational schema. "
        "Restore a verified database backup instead."
    )

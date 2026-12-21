"""Read-only preflight for the explicitly configured isolated SmartDMS test database.

This script never creates a database, changes schema, or writes application data.
Set DATABASE_URL to the intended database before running it.
"""
from sqlalchemy import create_engine, text

from app.config import settings


def main() -> None:
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            # Make every statement in this transaction read-only.
            connection.execute(text("SET TRANSACTION READ ONLY"))
            database = connection.execute(
                text("SELECT current_database()")
            ).scalar_one()
            print("Connected database:", database)
            print("Configured task-write database:", settings.task_writes_database)
            print("Configured migration database:", settings.migration_database_name)

            if database in settings.protected_database_names:
                raise RuntimeError(
                    f"SAFETY STOP: {database!r} is protected. No inspection beyond database identity."
                )
            if database != "smartdms_test_clean":
                raise RuntimeError(
                    "SAFETY STOP: expected smartdms_test_clean. "
                    "This script will not inspect another database."
                )
            if settings.task_writes_database != database:
                raise RuntimeError(
                    "Configuration mismatch: TASK_WRITES_DATABASE does not match the connected database."
                )
            if settings.migration_database_name != database:
                raise RuntimeError(
                    "Configuration mismatch: MIGRATION_DATABASE_NAME does not match the connected database."
                )

            revision = connection.execute(text("""
                SELECT version_num FROM public.alembic_version
                ORDER BY version_num
            """)).scalars().all()
            print("Alembic revision:", ", ".join(revision) if revision else "<empty>")

            tables = set(connection.execute(text("""
                SELECT tablename FROM pg_tables WHERE schemaname = 'public'
            """)).scalars().all())
            required = {"work_tasks", "document_receipts", "contacts"}
            print("Required tables present:", ", ".join(sorted(required & tables)))
            missing = required - tables
            if missing:
                print("Missing required tables:", ", ".join(sorted(missing)))
                return

            columns = set(connection.execute(text("""
                SELECT column_name FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'work_tasks'
            """)).scalars().all())
            print("work_tasks.task_issued_by_contact_id:",
                  "PRESENT" if "task_issued_by_contact_id" in columns else "MISSING")
            print("work_tasks.receipt_id:",
                  "PRESENT" if "receipt_id" in columns else "MISSING")

            task_count = connection.execute(
                text("SELECT COUNT(*) FROM public.work_tasks")
            ).scalar_one()
            print("Existing work_tasks rows:", task_count)

            receipt_columns = set(connection.execute(text("""
                SELECT column_name FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'document_receipts'
            """)).scalars().all())
            if {"receipt_id", "task_issued_by_contact_id"} <= columns and "sender_contact_id" in receipt_columns:
                eligible = connection.execute(text("""
                    SELECT COUNT(*)
                    FROM public.work_tasks wt
                    JOIN public.document_receipts dr
                      ON wt.receipt_id::text = dr.id::text
                    WHERE wt.task_issued_by_contact_id IS NULL
                      AND dr.sender_contact_id IS NOT NULL
                """)).scalar_one()
                print("Tasks eligible for issuer backfill:", eligible)
            else:
                print("Backfill estimate: unavailable (required columns are missing)")

            print("READ-ONLY PREFLIGHT COMPLETE")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()

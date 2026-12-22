from sqlalchemy import text
from app.auth import get_db

db = next(get_db())

try:
    database = db.execute(text("SELECT current_database()")).scalar_one()
    print("DATABASE:", database)

    # This script is strictly read-only. Allow the two known protected databases
    # for schema inspection; this does not enable migrations or application writes.
    allowed_databases = {"smartdms_test", "smartdms_test_clean", "smartdms_rebuild"}
    if database not in allowed_databases:
        raise RuntimeError(
            f"SAFETY STOP: database {database!r} is not in the read-only inspection allowlist"
        )

    print("\\n=== ALEMBIC REVISION ===")
    has_version_table = db.execute(text("""
        SELECT EXISTS (
            SELECT 1
            FROM information_schema.tables
            WHERE table_schema = 'public'
              AND table_name = 'alembic_version'
        )
    """)).scalar_one()
    if has_version_table:
        revisions = db.execute(
            text("SELECT version_num FROM public.alembic_version ORDER BY version_num")
        ).scalars().all()
        print("alembic_version:", ", ".join(revisions) if revisions else "<empty>")
    else:
        print("alembic_version: TABLE MISSING")

    print("\n=== COLUMNS ===")
    columns = db.execute(text("""
        SELECT c.table_name, c.ordinal_position, c.column_name,
               c.data_type, c.is_nullable, c.column_default
        FROM information_schema.columns c
        JOIN information_schema.tables t
          ON t.table_schema = c.table_schema
         AND t.table_name = c.table_name
        WHERE c.table_schema = 'public'
          AND t.table_type = 'BASE TABLE'
        ORDER BY c.table_name, c.ordinal_position
    """)).all()

    for table, pos, name, dtype, nullable, default in columns:
        print(f"{table}.{name} | {dtype} | nullable={nullable} | default={default}")

    print("\n=== PRIMARY AND UNIQUE CONSTRAINTS ===")
    constraints = db.execute(text("""
        SELECT tc.table_name, tc.constraint_type, tc.constraint_name,
               string_agg(kcu.column_name, ', ' ORDER BY kcu.ordinal_position)
        FROM information_schema.table_constraints tc
        LEFT JOIN information_schema.key_column_usage kcu
          ON kcu.constraint_schema = tc.constraint_schema
         AND kcu.constraint_name = tc.constraint_name
         AND kcu.table_name = tc.table_name
        WHERE tc.constraint_schema = 'public'
          AND tc.constraint_type IN ('PRIMARY KEY', 'UNIQUE')
        GROUP BY tc.table_name, tc.constraint_type, tc.constraint_name
        ORDER BY tc.table_name, tc.constraint_type, tc.constraint_name
    """)).all()

    for table, kind, name, cols in constraints:
        print(f"{table} | {kind} | {name} | {cols}")

    print("\n=== FOREIGN KEYS ===")
    foreign_keys = db.execute(text("""
        SELECT tc.table_name, kcu.column_name,
               ccu.table_name AS referenced_table,
               ccu.column_name AS referenced_column,
               tc.constraint_name
        FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kcu
          ON kcu.constraint_schema = tc.constraint_schema
         AND kcu.constraint_name = tc.constraint_name
        JOIN information_schema.constraint_column_usage ccu
          ON ccu.constraint_schema = tc.constraint_schema
         AND ccu.constraint_name = tc.constraint_name
        WHERE tc.constraint_schema = 'public'
          AND tc.constraint_type = 'FOREIGN KEY'
        ORDER BY tc.table_name, kcu.column_name
    """)).all()

    for row in foreign_keys:
        print(" | ".join(str(v) for v in row))

    print("\n=== EXACT ROW COUNTS ===")
    tables = db.execute(text("""
        SELECT tablename FROM pg_tables
        WHERE schemaname = 'public'
        ORDER BY tablename
    """)).scalars().all()

    for table in tables:
        # Table names originate from PostgreSQL's own catalog.
        quoted = '"' + table.replace('"', '""') + '"'
        count = db.execute(
            text(f"SELECT COUNT(*) FROM public.{quoted}")
        ).scalar_one()
        print(f"{table} | {count}")

    print("\nREAD-ONLY SCHEMA AND DATA INVENTORY COMPLETE")
finally:
    db.close()

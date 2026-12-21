"""Safely copy SmartDMS identities from smartdms_rebuild to smartdms_test_clean.

The source connection is opened in a PostgreSQL READ ONLY transaction.
No source rows are changed. Target writes require the explicit --apply flag.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection


BACKEND_DIR = Path(__file__).resolve().parents[1]
SOURCE_ENV = BACKEND_DIR / ".env"
TARGET_ENV = BACKEND_DIR / ".env.clean"
EXPECTED_SOURCE_DB = "smartdms_rebuild"
EXPECTED_TARGET_DB = "smartdms_test_clean"

# Dependency order: permissions/roles first, then users, then their links.
TABLES = (
    ("app_permissions", ("id",)),
    ("app_roles", ("id",)),
    ("role_permissions", ("role_id", "permission_id")),
    ("users", ("id",)),
    ("user_roles", ("user_id", "role_id")),
    ("user_post_assignments", ("id",)),
)


def database_url(env_path: Path) -> str:
    if not env_path.is_file():
        raise SystemExit(f"Required environment file not found: {env_path}")
    values = dotenv_values(env_path)
    url = values.get("DATABASE_URL")
    if not url:
        raise SystemExit(f"DATABASE_URL is missing in {env_path.name}")
    return str(url)


def current_database(connection: Connection) -> str:
    return str(connection.execute(text("SELECT current_database()")).scalar_one())


def read_rows(connection: Connection, table: str) -> list[dict]:
    return [dict(row) for row in connection.execute(
        text(f'SELECT * FROM public."{table}"')
    ).mappings().all()]


def table_columns(connection: Connection, table: str) -> set[str]:
    return set(connection.execute(
        text("""
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = :table
        """),
        {"table": table},
    ).scalars().all())


def ensure_compatible(source: Connection, target: Connection) -> None:
    for table, _ in TABLES:
        source_columns = table_columns(source, table)
        target_columns = table_columns(target, table)
        if not source_columns or not target_columns:
            raise SystemExit(f"Required table public.{table} is missing.")
        if source_columns != target_columns:
            missing_target = sorted(source_columns - target_columns)
            missing_source = sorted(target_columns - source_columns)
            raise SystemExit(
                f"Schema mismatch for {table}; target missing {missing_target}, "
                f"source missing {missing_source}. No writes performed."
            )


def ensure_no_identity_collisions(
    target: Connection, users: list[dict], roles: list[dict], permissions: list[dict]
) -> None:
    checks = (
        ("users", users, ("username", "email")),
        ("app_roles", roles, ("role_code", "role_name")),
        ("app_permissions", permissions, ("permission_code",)),
    )
    for table, source_rows, unique_columns in checks:
        for row in source_rows:
            for column in unique_columns:
                existing = target.execute(
                    text(
                        f'SELECT id FROM public."{table}" '
                        f'WHERE "{column}" = :value'
                    ),
                    {"value": row[column]},
                ).scalar_one_or_none()
                if existing is not None and str(existing) != str(row["id"]):
                    raise SystemExit(
                        f"Identity conflict: target {table}.{column} "
                        f"already belongs to a different ID. No writes performed."
                    )


def insert_rows(
    target: Connection, table: str, rows: list[dict], conflict_columns: tuple[str, ...]
) -> int:
    if not rows:
        return 0
    columns = list(rows[0])
    quoted_columns = ", ".join(f'"{column}"' for column in columns)
    binds = ", ".join(f":{column}" for column in columns)
    conflict = ", ".join(f'"{column}"' for column in conflict_columns)

    if table in ("role_permissions", "user_roles"):
        action = "DO NOTHING"
    else:
        updates = [column for column in columns if column not in conflict_columns]
        action = (
            "DO UPDATE SET " + ", ".join(f'"{column}" = EXCLUDED."{column}"' for column in updates)
            if updates else "DO NOTHING"
        )

    statement = text(
        f'INSERT INTO public."{table}" ({quoted_columns}) '
        f'VALUES ({binds}) ON CONFLICT ({conflict}) {action}'
    )
    target.execute(statement, rows)
    return len(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="commit identity transfer to smartdms_test_clean (default is dry-run)",
    )
    args = parser.parse_args()

    source_engine = create_engine(database_url(SOURCE_ENV), pool_pre_ping=True)
    target_engine = create_engine(database_url(TARGET_ENV), pool_pre_ping=True)

    try:
        with source_engine.connect() as source:
            with source.begin():
                source.execute(text("SET TRANSACTION READ ONLY"))
                source_name = current_database(source)
                if source_name != EXPECTED_SOURCE_DB:
                    raise SystemExit(
                        f"Source safety check failed: got {source_name!r}; "
                        f"expected {EXPECTED_SOURCE_DB!r}."
                    )
                source_rows = {table: read_rows(source, table) for table, _ in TABLES}

                with target_engine.connect() as target:
                    # Begin before the preflight SELECTs so SQLAlchemy 2.x
                    # does not leave an implicit transaction open.
                    with target.begin():
                        target_name = current_database(target)
                        if target_name != EXPECTED_TARGET_DB:
                            raise SystemExit(
                                f"Target safety check failed: got {target_name!r}; "
                                f"expected {EXPECTED_TARGET_DB!r}."
                            )
                        ensure_compatible(source, target)
                        ensure_no_identity_collisions(
                            target,
                            source_rows["users"],
                            source_rows["app_roles"],
                            source_rows["app_permissions"],
                        )
                        # Post assignments reference organization_posts, which
                        # are intentionally not copied by this identity-only job.
                        # Refuse the whole transaction if the clean DB does not
                        # already contain every referenced post ID.
                        missing_posts = sorted({
                            str(row["post_id"])
                            for row in source_rows["user_post_assignments"]
                            if target.execute(
                                text("SELECT 1 FROM public.organization_posts WHERE id = :id"),
                                {"id": row["post_id"]},
                            ).scalar_one_or_none() is None
                        })
                        if missing_posts:
                            raise SystemExit(
                                "Target organization_posts is missing post IDs "
                                f"required by source user assignments ({len(missing_posts)} missing). "
                                "No target rows were changed; sync organization structure first."
                            )

                        print(f"Source (READ ONLY): {source_name}")
                        print(f"Target: {target_name}")
                        for table, _ in TABLES:
                            print(f"{table}: {len(source_rows[table])} source rows")

                        if not args.apply:
                            print("DRY RUN ONLY. No target rows were changed.")
                            print("Review counts, then rerun with --apply to commit.")
                            return

                        copied = {}
                        for table, conflict_columns in TABLES:
                            copied[table] = insert_rows(
                                target, table, source_rows[table], conflict_columns
                            )
                    print("Identity transfer committed to smartdms_test_clean.")
                    for table, count in copied.items():
                        print(f"{table}: processed {count} source rows")
    finally:
        source_engine.dispose()
        target_engine.dispose()


if __name__ == "__main__":
    main()

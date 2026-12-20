"""Read-only readiness endpoints for the rebuilt SmartDMS schema.

These endpoints are intentionally read-only. They never create tables, run migrations,
seed official policy values, or write to the database.
"""

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings

router = APIRouter(prefix="/api/rebuild", tags=["Rebuild readiness"])

# Explicit allowlist: callers cannot inject table names into SQL.
MASTER_TABLES = {
    "security-classifications": ("security_classifications", "classification_name"),
    "communication-types": ("communication_types", "type_name"),
    "delivery-modes": ("delivery_modes", "mode_name"),
    "sender-types": ("sender_types", "type_name"),
    "languages": ("languages", "language_name"),
    "organization-units": ("organization_units", "unit_name"),
    "designations": ("designations", "designation_name"),
}

EXPECTED_DATABASE = "smartdms_rebuild"


def _connect():
    if not settings.database_url:
        raise HTTPException(status_code=503, detail="DATABASE_URL is not configured")
    try:
        engine = create_engine(settings.database_url, pool_pre_ping=True)
        with engine.connect() as conn:
            db_name = conn.execute(text("SELECT current_database()")).scalar_one()
            if db_name != EXPECTED_DATABASE:
                raise HTTPException(
                    status_code=503,
                    detail=f"Safety guard: configured database is '{db_name}', expected '{EXPECTED_DATABASE}'. No query was run against application tables.",
                )
            yield conn
    except HTTPException:
        raise
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Database connection/query failed")
    finally:
        try:
            engine.dispose()
        except UnboundLocalError:
            pass


@router.get("/status")
def rebuild_status():
    """Check target DB identity and report expected schema/table readiness."""
    gen = _connect()
    conn = next(gen)
    try:
        rows = (
            conn.execute(
                text("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
        """)
            )
            .scalars()
            .all()
        )
        present = set(rows)
        expected = [
            "user_accounts",
            "organization_units",
            "organization_posts",
            "security_classifications",
            "communication_types",
            "delivery_modes",
            "sender_types",
            "languages",
            "document_receipts",
            "receipt_attachments",
            "receipt_audit_events",
            "receipt_movements",
        ]
        return {
            "database": EXPECTED_DATABASE,
            "mode": "read-only readiness",
            "tables_present": len(present),
            "expected_tables": {name: {"exists": name in present} for name in expected},
            "missing_expected_tables": [
                name for name in expected if name not in present
            ],
            "writes_performed": False,
            "migrations_run": False,
        }
    finally:
        try:
            next(gen)
        except StopIteration:
            pass


@router.get("/masters/{master_name}")
def list_master(master_name: str, limit: int = Query(100, ge=1, le=500)):
    """Read active master records only; does not seed or modify values."""
    spec = MASTER_TABLES.get(master_name)
    if spec is None:
        raise HTTPException(
            status_code=404, detail="Master list is not exposed by this endpoint"
        )
    table, label_col = spec
    gen = _connect()
    conn = next(gen)
    try:
        exists = conn.execute(
            text("""
            SELECT EXISTS (
                SELECT 1 FROM information_schema.tables
                WHERE table_schema='public' AND table_name=:table
            )
        """),
            {"table": table},
        ).scalar_one()
        if not exists:
            raise HTTPException(
                status_code=404, detail=f"Required table '{table}' is missing"
            )
        # Table and column are selected from the hard-coded allowlist above.
        rows = (
            conn.execute(
                text(
                    f'SELECT id::text AS id, "{label_col}" AS name, is_active '
                    f'FROM public."{table}" WHERE is_active = true '
                    f'ORDER BY "{label_col}" LIMIT :limit'
                ),
                {"limit": limit},
            )
            .mappings()
            .all()
        )
        return {
            "items": [dict(row) for row in rows],
            "count": len(rows),
            "read_only": True,
        }
    finally:
        try:
            next(gen)
        except StopIteration:
            pass

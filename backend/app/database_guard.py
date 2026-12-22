"""Fail-closed guard ensuring a session uses the database selected by configuration."""

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.config import settings


def configured_database_name() -> str:
    """Return the database name from the selected environment's DATABASE_URL."""
    try:
        database_name = make_url(settings.database_url).database
    except Exception as exc:
        raise RuntimeError("SmartDMS DATABASE_URL is invalid; database access is blocked.") from exc

    if not database_name or not str(database_name).strip():
        raise RuntimeError("SmartDMS DATABASE_URL does not specify a database; database access is blocked.")

    return str(database_name).strip()


def require_configured_database(db: Session, operation: str = "database operation") -> None:
    """Allow the operation only when PostgreSQL confirms the configured database."""
    expected = configured_database_name()
    actual = db.execute(text("SELECT current_database()")).scalar_one()

    if actual != expected:
        raise HTTPException(
            status_code=503,
            detail=(
                f"Safety guard: {operation} is disabled because the active connection "
                f"uses database {actual!r}, while the selected environment configures "
                f"{expected!r}. No operation was performed."
            ),
        )

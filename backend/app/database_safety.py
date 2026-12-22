"""Database guard tied to the database explicitly selected by DATABASE_URL."""

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.config import settings


def require_configured_database(db: Session, operation: str = "operation") -> None:
    """Reject accidental cross-database access while supporting selected env files.

    The expected database is parsed from the active DATABASE_URL. With .env.clean,
    this permits smartdms_test_clean; with the normal .env, the existing rebuild
    database remains the selected target. Protected/source databases are not
    changed by this guard; write-specific protections remain separately enforced.
    """
    expected = make_url(settings.database_url).database
    actual = db.execute(text("SELECT current_database()")).scalar_one()
    if (
        not expected
        or actual != expected
        or actual in settings.protected_database_names
    ):
        raise HTTPException(
            status_code=503,
            detail=(
                f"Database safety guard blocked {operation}: configured database "
                f"is {expected or 'unset'}, connected database is {actual}; "
                "protected databases cannot be used by the application."
            ),
        )

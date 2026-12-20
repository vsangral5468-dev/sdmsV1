from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.current_user import get_current_user
from app.database import SessionLocal
from app.security import create_access_token, verify_password

router = APIRouter(prefix="/auth", tags=["Authentication"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _identity_payload(db: Session, user_id: UUID) -> dict:
    row = (
        db.execute(
            text("""
            SELECT u.id, u.username, u.email, u.display_name, u.is_active
            FROM public.users AS u
            WHERE u.id = :user_id
        """),
            {"user_id": user_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise HTTPException(status_code=401, detail="Invalid or inactive account")

    roles = (
        db.execute(
            text("""
            SELECT r.role_code
            FROM public.user_roles ur
            JOIN public.app_roles r ON r.id = ur.role_id
            WHERE ur.user_id = :user_id AND r.is_active = TRUE
            ORDER BY r.role_code
        """),
            {"user_id": user_id},
        )
        .scalars()
        .all()
    )

    permissions = (
        db.execute(
            text("""
            SELECT DISTINCT p.permission_code
            FROM public.user_roles ur
            JOIN public.app_roles r ON r.id = ur.role_id AND r.is_active = TRUE
            JOIN public.role_permissions rp ON rp.role_id = r.id
            JOIN public.app_permissions p
              ON p.id = rp.permission_id AND p.is_active = TRUE
            WHERE ur.user_id = :user_id
            ORDER BY p.permission_code
        """),
            {"user_id": user_id},
        )
        .scalars()
        .all()
    )

    legacy_role = (
        "admin"
        if "SYSTEM_ADMIN" in roles
        else (roles[0].lower() if roles else "unassigned")
    )
    return {
        "id": str(row["id"]),
        "username": row["username"],
        "email": row["email"],
        "display_name": row["display_name"],
        "role": legacy_role,
        "roles": list(roles),
        "permissions": list(permissions),
    }


@router.post("/login")
def login(
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    now = datetime.now(UTC)
    user = (
        db.execute(
            text("""
            SELECT id, username, email, password_hash, display_name, is_active,
                   failed_login_attempts, locked_until
            FROM public.users
            WHERE username = :username
        """),
            {"username": form.username.strip()},
        )
        .mappings()
        .first()
    )

    # Keep response generic to avoid disclosing whether a username exists.
    if not user or not user["is_active"]:
        raise HTTPException(status_code=401, detail="Invalid username or password")

    locked_until = user["locked_until"]
    if locked_until is not None and locked_until > now:
        raise HTTPException(status_code=423, detail="Account temporarily locked")

    if not verify_password(form.password, user["password_hash"]):
        attempts = int(user["failed_login_attempts"] or 0) + 1
        lock_until = now + timedelta(minutes=15) if attempts >= 5 else None
        db.execute(
            text("""
                UPDATE public.users
                SET failed_login_attempts = :attempts,
                    locked_until = :locked_until,
                    updated_at = :now
                WHERE id = :user_id
            """),
            {
                "attempts": attempts,
                "locked_until": lock_until,
                "now": now,
                "user_id": user["id"],
            },
        )
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid username or password")

    db.execute(
        text("""
            UPDATE public.users
            SET failed_login_attempts = 0, locked_until = NULL,
                updated_at = :now
            WHERE id = :user_id
        """),
        {"now": now, "user_id": user["id"]},
    )
    db.commit()

    return {
        "access_token": create_access_token(str(user["id"])),
        "token_type": "bearer",
        "expires_in": 15 * 60,
    }


@router.post("/refresh")
def refresh_session(user=Depends(get_current_user)):
    """Issue a fresh 15-minute access token for an authenticated, active session."""
    return {
        "access_token": create_access_token(str(user.id)),
        "token_type": "bearer",
        "expires_in": 15 * 60,
    }


@router.get("/me")
def me(
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _identity_payload(db, user.id)

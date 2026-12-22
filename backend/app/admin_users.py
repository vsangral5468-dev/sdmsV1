from __future__ import annotations

from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import get_db
from app.current_user import get_current_user
from app.database_guard import require_configured_database
from app.permissions import require_permissions
from app.security import hash_password

router = APIRouter(prefix="/api/admin/users", tags=["User Administration"])

ASSIGNABLE_ROLES = {
    "DAK_RECEIPT_CLERK",
    "DEALING_ASSISTANT",
    "RECORDS_OFFICER",
    "SECTION_OFFICER",
    "SYSTEM_ADMIN",
}


class UserCreate(BaseModel):
    username: str = Field(
        min_length=3,
        max_length=100,
        pattern=r"^[A-Za-z0-9._-]+$",
    )
    email: str = Field(min_length=5, max_length=254)
    display_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=12, max_length=256)
    role_code: str = Field(min_length=1, max_length=64)


def _check_database(db: Session) -> None:
    require_configured_database(db, "user administration")


    if name != "smartdms_rebuild":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=("User administration is enabled only for smartdms_rebuild"),
        )


@router.get("")
def list_users(
    include_inactive: bool = Query(default=False),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
    _permission=Depends(require_permissions("users.read")),
):
    _check_database(db)

    where_clause = "" if include_inactive else "WHERE u.is_active = TRUE"

    rows = (
        db.execute(
            text(
                f"""
            SELECT
                u.id,
                u.username,
                u.email,
                u.display_name,
                u.is_active,
                COALESCE(
                    array_agg(DISTINCT r.role_code)
                        FILTER (
                            WHERE r.role_code IS NOT NULL
                        ),
                    ARRAY[]::varchar[]
                ) AS roles
            FROM public.users AS u
            LEFT JOIN public.user_roles AS ur
                ON ur.user_id = u.id
            LEFT JOIN public.app_roles AS r
                ON r.id = ur.role_id
                AND r.is_active = TRUE
            {where_clause}
            GROUP BY
                u.id,
                u.username,
                u.email,
                u.display_name,
                u.is_active
            ORDER BY u.username
            """
            )
        )
        .mappings()
        .all()
    )

    return {
        "items": [dict(row) for row in rows],
        "count": len(rows),
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    actor=Depends(get_current_user),
    db: Session = Depends(get_db),
    _permission=Depends(require_permissions("users.manage")),
):
    _check_database(db)

    username = payload.username.strip()
    email = payload.email.strip().lower()
    display_name = payload.display_name.strip()
    role_code = payload.role_code.strip().upper()

    if not username or not display_name or not email:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=("Username, email and display name are required"),
        )

    if "@" not in email or email.startswith("@") or email.endswith("@"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Enter a valid email address",
        )

    if role_code not in ASSIGNABLE_ROLES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Unknown role_code",
        )

    # Only an existing SYSTEM_ADMIN may create another
    # SYSTEM_ADMIN account.
    if role_code == "SYSTEM_ADMIN":
        is_system_admin = db.execute(
            text(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM public.user_roles AS ur
                    JOIN public.app_roles AS r
                        ON r.id = ur.role_id
                    WHERE ur.user_id = :user_id
                        AND r.role_code = 'SYSTEM_ADMIN'
                        AND r.is_active = TRUE
                )
                """
            ),
            {"user_id": actor.id},
        ).scalar_one()

        if not is_system_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=("Only a system administrator can assign SYSTEM_ADMIN"),
            )

    # This query returns the UUID value itself, not a row
    # mapping. Pass it directly as role_id.
    role_id = db.execute(
        text(
            """
            SELECT id
            FROM public.app_roles
            WHERE role_code = :role_code
                AND is_active = TRUE
            """
        ),
        {"role_code": role_code},
    ).scalar_one_or_none()

    if role_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Requested role is missing or inactive",
        )

    try:
        password_hash = hash_password(payload.password)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    user_id = uuid4()

    try:
        db.execute(
            text(
                """
                INSERT INTO public.users (
                    id,
                    username,
                    email,
                    password_hash,
                    display_name,
                    role,
                    is_active,
                    created_at,
                    failed_login_attempts,
                    updated_at
                )
                VALUES (
                    :id,
                    :username,
                    :email,
                    :password_hash,
                    :display_name,
                    :legacy_role,
                    TRUE,
                    now(),
                    0,
                    now()
                )
                """
            ),
            {
                "id": user_id,
                "username": username,
                "email": email,
                "password_hash": password_hash,
                "display_name": display_name,
                "legacy_role": (
                    "admin" if role_code == "SYSTEM_ADMIN" else role_code.lower()
                ),
            },
        )

        db.execute(
            text(
                """
                INSERT INTO public.user_roles (
                    user_id,
                    role_id,
                    assigned_by_user_id,
                    assigned_at
                )
                VALUES (
                    :user_id,
                    :role_id,
                    :actor_id,
                    now()
                )
                """
            ),
            {
                "user_id": user_id,
                "role_id": role_id,
                "actor_id": actor.id,
            },
        )

        db.commit()

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email already exists",
        ) from exc

    except Exception:
        db.rollback()
        raise

    return {
        "id": str(user_id),
        "username": username,
        "email": email,
        "display_name": display_name,
        "role_code": role_code,
        "is_active": True,
    }


@router.get("/active-users")
def list_active_users(
    db: Session = Depends(get_db),
    user=Depends(get_current_user),  # <-- Only requires being logged in
):
    """List all active users for assignment dropdowns."""
    rows = (
        db.execute(
            text("""
        SELECT id::text, username, role 
        FROM public.users 
        WHERE is_active = true 
        ORDER BY username
    """)
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows]}

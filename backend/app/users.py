from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pwdlib import PasswordHash
from pydantic import BaseModel, Field
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.current_user import get_db
from app.models import User
from app.permissions import require_admin

router = APIRouter(prefix="/users", tags=["User Management"])
password_hasher = PasswordHash.recommended()

ALLOWED_ROLES = {"admin", "department_user", "viewer"}


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=12, max_length=256)
    role: str = "viewer"
    full_name: str | None = Field(default=None, max_length=200)
    department_id: UUID | None = None


class UserStatusUpdate(BaseModel):
    is_active: bool


def _fields():
    return {column.key: column for column in inspect(User).columns}


def _safe_user(user):
    data = {}
    for column in inspect(User).columns:
        name = column.key
        if name.lower() in {
            "password",
            "password_hash",
            "hashed_password",
            "password_digest",
            "salt",
        }:
            continue

        value = getattr(user, name, None)
        if isinstance(value, UUID):
            value = str(value)
        data[name] = value
    return data


@router.post("", status_code=status.HTTP_201_CREATED)
def create_user(
    body: UserCreate,
    db: Session = Depends(get_db),
    admin=Depends(require_admin),
):
    fields = _fields()
    username_field = next(
        (name for name in ("username", "user_name", "login") if name in fields),
        None,
    )
    password_field = next(
        (
            name
            for name in ("password_hash", "hashed_password", "password_digest")
            if name in fields
        ),
        None,
    )
    role_field = next(
        (name for name in ("role", "user_role") if name in fields),
        None,
    )

    if not username_field or not password_field or not role_field:
        raise HTTPException(500, "User model configuration is incomplete.")

    role = body.role.strip().lower()
    if role not in ALLOWED_ROLES:
        raise HTTPException(422, "Unsupported role.")

    username = body.username.strip()
    if not username:
        raise HTTPException(422, "Username cannot be empty.")

    if db.query(User).filter(getattr(User, username_field) == username).first():
        raise HTTPException(409, "Username already exists.")

    values = {
        username_field: username,
        password_field: password_hasher.hash(body.password),
        role_field: role,
    }

    if "display_name" in fields:
        values["display_name"] = (body.full_name or username).strip() or username
    elif "full_name" in fields and body.full_name:
        values["full_name"] = body.full_name.strip()

    if "department_id" in fields and body.department_id:
        values["department_id"] = body.department_id

    if "is_active" in fields:
        values["is_active"] = True
    elif "active" in fields:
        values["active"] = True

    # Keep required email for schema compatibility; never use it for login.
    if "email" in fields:
        email_column = fields["email"]
        if not email_column.nullable and "email" not in values:
            values["email"] = f"{username.lower()}@smartdms.invalid"

    missing = [
        name
        for name, column in fields.items()
        if name not in values
        and not column.nullable
        and column.default is None
        and column.server_default is None
        and not column.primary_key
        and not column.autoincrement
    ]
    if missing:
        raise HTTPException(
            422,
            "Additional required User fields need handling: " + ", ".join(missing),
        )

    try:
        user = User(**values)
        db.add(user)
        db.flush()
        record_audit(
            db,
            actor=admin,
            action="user.created",
            entity_type="user",
            entity_id=user.id,
            details={"role": role},
        )
        db.commit()
        db.refresh(user)
        return _safe_user(user)
    except IntegrityError as exc:
        db.rollback()
        print("TEST DATABASE INTEGRITY DETAIL:", repr(exc.orig))
        raise HTTPException(409, "A unique user field already exists.")
    except Exception:
        db.rollback()
        raise


@router.get("")
def list_users(
    db: Session = Depends(get_db),
    admin=Depends(require_admin),
):
    users = db.query(User).all()
    return [_safe_user(user) for user in users]


@router.patch("/{user_id}/status")
def update_user_status(
    user_id: UUID,
    body: UserStatusUpdate,
    db: Session = Depends(get_db),
    admin=Depends(require_admin),
):
    fields = _fields()
    active_field = next(
        (name for name in ("is_active", "active") if name in fields),
        None,
    )
    if not active_field:
        raise HTTPException(500, "User model has no active-status field.")

    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found.")

    if getattr(user, "id", None) == getattr(admin, "id", None):
        if not body.is_active:
            raise HTTPException(
                409, "Administrators cannot deactivate their own account."
            )

    setattr(user, active_field, body.is_active)
    record_audit(
        db,
        actor=admin,
        action="user.status_changed",
        entity_type="user",
        entity_id=user_id,
        details={"is_active": body.is_active},
    )
    db.commit()
    db.refresh(user)
    return _safe_user(user)

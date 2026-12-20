"""Contacts API: unified contact list for senders, recipients, pertains-to, and assignees.
Organization and Rank now come from the Organizations and Ranks masters.
Safety: guarded to smartdms_rebuild.
"""

import json
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import get_db
from app.current_user import get_current_user

router = APIRouter(prefix="/api/contacts", tags=["Contacts"])
EXPECTED_DATABASE = "smartdms_rebuild"

OPTIONAL_STRING_FIELDS = (
    "contact_rank",
    "organization",
    "designation",
    "address",
    "phone",
    "email",
)


class ContactCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    contact_name: str = Field(min_length=1, max_length=250)
    contact_type: str = Field(min_length=1, max_length=100)
    contact_rank: str | None = Field(default=None, max_length=200)
    organization: str | None = Field(default=None, max_length=250)
    designation: str | None = Field(default=None, max_length=200)
    organization_id: str | None = None
    rank_id: str | None = None
    address: str | None = None
    phone: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=200)
    identity_scope: str = Field(default="EXTERNAL", max_length=20)
    organization_unit_id: str | None = None

    @field_validator(*OPTIONAL_STRING_FIELDS, mode="before")
    @classmethod
    def empty_string_to_none(cls, v: Any) -> Any:
        if isinstance(v, str) and v.strip() == "":
            return None
        return v


class ContactUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    contact_name: str | None = Field(default=None, min_length=1, max_length=250)
    contact_type: str | None = Field(default=None, max_length=100)
    contact_rank: str | None = Field(default=None, max_length=200)
    organization: str | None = Field(default=None, max_length=250)
    designation: str | None = Field(default=None, max_length=200)
    organization_id: str | None = None
    rank_id: str | None = None
    address: str | None = None
    phone: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=200)
    identity_scope: str | None = Field(default=None, max_length=20)
    organization_unit_id: str | None = None
    is_active: bool | None = None

    @field_validator(*OPTIONAL_STRING_FIELDS, mode="before")
    @classmethod
    def empty_string_to_none(cls, v: Any) -> Any:
        if isinstance(v, str) and v.strip() == "":
            return None
        return v


def _guard_database(db: Session) -> None:
    name = db.execute(text("SELECT current_database()")).scalar_one()
    if name != EXPECTED_DATABASE:
        raise HTTPException(
            503,
            f"Safety guard: expected {EXPECTED_DATABASE}; configured database is {name}.",
        )


def _require_permission(db: Session, user: Any, permission: str) -> None:
    role = db.execute(
        text("SELECT role FROM public.users WHERE id=:uid"), {"uid": user.id}
    ).scalar()
    if str(role or "").lower() == "admin":
        return
    granted = set(
        db.execute(
            text("""
        SELECT DISTINCT p.permission_code
        FROM public.user_roles ur
        JOIN public.app_roles r ON r.id=ur.role_id AND r.is_active=true
        JOIN public.role_permissions rp ON rp.role_id=r.id
        JOIN public.app_permissions p ON p.id=rp.permission_id AND p.is_active=true
        WHERE ur.user_id=:uid
    """),
            {"uid": user.id},
        )
        .scalars()
        .all()
    )
    if permission not in granted:
        raise HTTPException(403, f"Missing permission: {permission}")


def _audit(
    db: Session, contact_id: str, event_type: str, user_id: str, after: dict
) -> None:
    payload = dict(after)
    payload["_actor_user_id"] = user_id
    db.execute(
        text("""
        INSERT INTO public.workflow_events
        (target_type, target_id, event_type, event_at, after_data)
        VALUES ('contact', :tid, :event, :at, CAST(:after AS jsonb))
    """),
        {
            "tid": contact_id,
            "event": event_type,
            "at": datetime.now(UTC),
            "after": json.dumps(payload, default=str),
        },
    )


def _contact_row(db: Session, contact_id: str) -> dict | None:
    """Full contact row with resolved organization and rank names."""
    row = (
        db.execute(
            text("""
        SELECT c.id::text AS id, c.contact_name, c.contact_rank, c.contact_type,
               c.organization, c.designation, c.address, c.phone, c.email, c.is_active,
               c.organization_id::text AS organization_id, c.rank_id::text AS rank_id,
               COALESCE(c.identity_scope, 'EXTERNAL') AS identity_scope,
               c.organization_unit_id,
               ou.unit_name AS internal_unit_name,
               COALESCE(o.organization_name, c.organization) AS organization_name,
               COALESCE(r.rank_name, c.designation, c.contact_rank) AS rank_name
        FROM public.contacts c
        LEFT JOIN public.organizations o ON o.id::text = c.organization_id::text
        LEFT JOIN public.ranks r ON r.id::text = c.rank_id::text
        LEFT JOIN public.organization_units ou ON ou.id::text = c.organization_unit_id
        WHERE c.id::text = :id
    """),
            {"id": contact_id},
        )
        .mappings()
        .first()
    )
    return dict(row) if row else None


# ---------- Endpoints ----------


@router.get("/types")
def list_contact_types(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "contacts.read")
    rows = (
        db.execute(
            text("""
        SELECT id::text AS id, type_name AS name
        FROM public.sender_types WHERE is_active=true ORDER BY type_name
    """)
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.get("/organizations")
def list_organizations_for_contacts(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    """Organizations dropdown for contact creation/editing."""
    _guard_database(db)
    _require_permission(db, user, "contacts.read")
    rows = (
        db.execute(
            text("""
        SELECT id::text AS id, organization_name AS name, organization_code AS code
        FROM public.organizations WHERE is_active=true
        ORDER BY organization_name
    """)
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.get("/ranks")
def list_ranks_for_contacts(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    """Ranks dropdown for contact creation/editing."""
    _guard_database(db)
    _require_permission(db, user, "contacts.read")
    rows = (
        db.execute(
            text("""
        SELECT id::text AS id, rank_name AS name, rank_code AS code
        FROM public.ranks WHERE is_active=true
        ORDER BY sort_order, rank_name
    """)
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.get("")
def list_contacts(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    q: str | None = None,
    contact_type: str | None = None,
    organization_id: str | None = None,
    identity_scope: str | None = Query(None, pattern="^(INTERNAL|EXTERNAL)$"),
    active_only: bool = True,
    limit: int = Query(200, ge=1, le=500),
):
    _guard_database(db)
    _require_permission(db, user, "contacts.read")
    rows = (
        db.execute(
            text("""
        SELECT c.id::text AS id, c.contact_name, c.contact_rank, c.contact_type,
               c.organization, c.designation, c.address, c.phone, c.email, c.is_active,
               c.organization_id::text AS organization_id, c.rank_id::text AS rank_id,
               COALESCE(c.identity_scope, 'EXTERNAL') AS identity_scope,
               c.organization_unit_id, ou.unit_name AS internal_unit_name,
               COALESCE(o.organization_name, c.organization) AS organization_name,
               COALESCE(r.rank_name, c.designation, c.contact_rank) AS rank_name
        FROM public.contacts c
        LEFT JOIN public.organizations o ON o.id::text = c.organization_id::text
        LEFT JOIN public.ranks r ON r.id::text = c.rank_id::text
        LEFT JOIN public.organization_units ou ON ou.id::text = c.organization_unit_id
        WHERE (:active = false OR c.is_active = true)
          AND (:q = '' OR c.contact_name ILIKE :pattern OR COALESCE(o.organization_name, c.organization) ILIKE :pattern)
          AND (:type = '' OR c.contact_type = :type)
          AND (:org = '' OR c.organization_id::text = :org)
          AND (:scope = '' OR COALESCE(c.identity_scope, 'EXTERNAL') = :scope)
        ORDER BY c.contact_name
        LIMIT :limit
    """),
            {
                "active": active_only,
                "q": q or "",
                "pattern": f"%{q or ''}%",
                "type": contact_type or "",
                "org": organization_id or "",
                "scope": identity_scope or "",
                "limit": limit,
            },
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.get("/{contact_id}")
def get_contact(
    contact_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "contacts.read")
    data = _contact_row(db, contact_id)
    if not data:
        raise HTTPException(404, "Contact not found")
    return {"contact": data}


@router.post("", status_code=201)
def create_contact(
    payload: ContactCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "contacts.create")
    data = payload.model_dump()

    if not (data.get("contact_name") or "").strip():
        raise HTTPException(422, "contact_name is required.")
    if not (data.get("contact_type") or "").strip():
        raise HTTPException(422, "contact_type is required.")
    data["identity_scope"] = (data.get("identity_scope") or "EXTERNAL").upper()
    if data["identity_scope"] not in {"INTERNAL", "EXTERNAL"}:
        raise HTTPException(422, "identity_scope must be INTERNAL or EXTERNAL.")
    if data["identity_scope"] == "INTERNAL":
        if not data.get("organization_unit_id"):
            raise HTTPException(422, "Select the internal department/office for this contact.")
        unit = db.execute(text("SELECT unit_name FROM public.organization_units WHERE id::text=:id AND is_active=true"), {"id": data["organization_unit_id"]}).scalar()
        if not unit:
            raise HTTPException(422, "Selected internal department/office is not active.")
        data["organization"] = unit
        data["organization_id"] = None
    else:
        data["organization_unit_id"] = None

    # If organization_id is provided, also fill the text snapshot for backward compat
    if data.get("organization_id"):
        org = db.execute(
            text(
                "SELECT organization_name FROM public.organizations WHERE id::text=:id AND is_active=true"
            ),
            {"id": data["organization_id"]},
        ).scalar()
        if org:
            data["organization"] = org

    if data.get("rank_id"):
        rank = db.execute(
            text(
                "SELECT rank_name FROM public.ranks WHERE id::text=:id AND is_active=true"
            ),
            {"id": data["rank_id"]},
        ).scalar()
        if rank:
            data["contact_rank"] = rank
            data["designation"] = rank

    now = datetime.now(UTC)
    data["created_by_user_id"] = str(user.id)
    data.setdefault("is_active", True)
    data.setdefault("created_at", now)
    data.setdefault("updated_at", now)

    try:
        columns = ",".join(data.keys())
        placeholders = ",".join(f":{c}" for c in data.keys())
        row = (
            db.execute(
                text(
                    f"INSERT INTO public.contacts ({columns}) VALUES ({placeholders}) RETURNING id::text"
                ),
                data,
            )
            .mappings()
            .one()
        )
        _audit(db, str(row["id"]), "CONTACT_CREATED", str(user.id), data)
        db.commit()
        return _contact_row(db, str(row["id"]))
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(422, f"Contact could not be saved: {e}")


@router.patch("/{contact_id}")
def update_contact(
    contact_id: str,
    payload: ContactUpdate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "contacts.create")
    data = {k: v for k, v in payload.model_dump().items() if v is not None}
    if not data:
        raise HTTPException(400, "No valid fields to update.")

    # Sync text snapshots when masters change
    if "organization_id" in data:
        org = db.execute(
            text(
                "SELECT organization_name FROM public.organizations WHERE id::text=:id AND is_active=true"
            ),
            {"id": data["organization_id"]},
        ).scalar()
        if org:
            data["organization"] = org

    if "rank_id" in data:
        rank = db.execute(
            text(
                "SELECT rank_name FROM public.ranks WHERE id::text=:id AND is_active=true"
            ),
            {"id": data["rank_id"]},
        ).scalar()
        if rank:
            data["contact_rank"] = rank
            data["designation"] = rank

    data["updated_at"] = datetime.now(UTC)
    data["updated_by_user_id"] = str(user.id)
    set_cols = [k for k in data]
    set_clause = ", ".join(f"{k} = :{k}" for k in set_cols)

    try:
        db.execute(
            text(f"UPDATE public.contacts SET {set_clause} WHERE id::text = :cid"),
            {**data, "cid": contact_id},
        )
        _audit(db, contact_id, "CONTACT_UPDATED", str(user.id), data)
        db.commit()
        return {"status": "updated"}
    except Exception as e:
        db.rollback()
        raise HTTPException(422, f"Contact could not be updated: {e}")


@router.post("/{contact_id}/deactivate")
def deactivate_contact(
    contact_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "contacts.create")
    try:
        db.execute(
            text(
                "UPDATE public.contacts SET is_active=false, updated_at=now() WHERE id::text=:id"
            ),
            {"id": contact_id},
        )
        _audit(db, contact_id, "CONTACT_DEACTIVATED", str(user.id), {})
        db.commit()
        return {"status": "deactivated"}
    except Exception as e:
        db.rollback()
        raise HTTPException(422, f"Contact could not be deactivated: {e}")

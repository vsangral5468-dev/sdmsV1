"""Organization structure API: departments, designations, posts, user-post assignments.

Safety: every request is guarded to smartdms_rebuild. This module does not create
or alter tables and never invents official values â€” administrators enter their own
departments, designations and posts. Changes are audited to master_data_audit.
"""

import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import get_db
from app.current_user import get_current_user

router = APIRouter(prefix="/api/organization", tags=["Organization"])

EXPECTED_DATABASE = "smartdms_rebuild"
ASSIGNMENT_TYPES = {"PRIMARY", "ADDITIONAL", "TEMPORARY", "ACTING"}


class DepartmentCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    department_code: str | None = Field(default=None, max_length=50)


class DesignationCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=50)


class PostCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    post_code: str = Field(min_length=1, max_length=50)
    post_name: str = Field(min_length=1, max_length=200)
    department_id: str
    designation_id: str | None = None
    parent_post_id: str | None = None
    marking_abbreviation: str | None = Field(default=None, max_length=20)


class PostUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    current_employee_id: str | None = None
    is_active: bool | None = None


class AssignmentCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    user_id: str
    post_id: str
    assignment_type: str = Field(default="PRIMARY", max_length=20)


def _guard_database(db: Session) -> None:
    name = db.execute(text("SELECT current_database()")).scalar_one()
    if name != EXPECTED_DATABASE:
        raise HTTPException(
            status_code=503,
            detail=f"Safety guard: expected {EXPECTED_DATABASE}; configured database is {name}. No organization operation performed.",
        )


def _require_permission(db: Session, user: Any, permission: str) -> None:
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
        raise HTTPException(status_code=403, detail=f"Missing permission: {permission}")


def _audit(
    db: Session,
    user_id: str,
    entity_table: str,
    entity_id: str | None,
    action: str,
    after: dict,
) -> None:
    db.execute(
        text("""
        INSERT INTO public.master_data_audit
        (actor_user_id, entity_table, entity_id, action, after_data)
        VALUES (:actor, :table, :eid, :action, CAST(:after AS jsonb))
    """),
        {
            "actor": user_id,
            "table": entity_table,
            "eid": entity_id,
            "action": action,
            "after": json.dumps(after, default=str),
        },
    )


def _integrity_message(
    exc: IntegrityError, unique_msg: str, fk_msg: str
) -> HTTPException:
    pgcode = getattr(getattr(exc, "orig", None), "pgcode", None)
    if pgcode == "23505":
        return HTTPException(status_code=409, detail=unique_msg)
    if pgcode == "23503":
        return HTTPException(status_code=422, detail=fk_msg)
    return HTTPException(
        status_code=422, detail="Operation rejected by a database constraint."
    )


# ---------- Departments ----------
@router.get("/departments")
def list_departments(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    limit: int = Query(200, ge=1, le=500),
):
    _guard_database(db)
    _require_permission(db, user, "org.read")
    rows = (
        db.execute(
            text("""
        SELECT id::text AS id, department_code, name, is_active, created_at
        FROM public.departments ORDER BY name LIMIT :limit
    """),
            {"limit": limit},
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.post("/departments", status_code=201)
def create_department(
    payload: DepartmentCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "org.manage")
    try:
        row = (
            db.execute(
                text("""
            INSERT INTO public.departments (name, department_code)
            VALUES (:name, :code) RETURNING *
        """),
                {"name": payload.name, "code": payload.department_code},
            )
            .mappings()
            .one()
        )
        _audit(db, str(user.id), "departments", str(row["id"]), "CREATE", dict(row))
        db.commit()
        return dict(row)
    except IntegrityError as exc:
        db.rollback()
        raise _integrity_message(
            exc,
            "Department name or code already exists.",
            "Referenced record does not exist.",
        )
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(status_code=422, detail="Department could not be created.")


# ---------- Designations ----------
@router.get("/designations")
def list_designations(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    limit: int = Query(200, ge=1, le=500),
):
    _guard_database(db)
    _require_permission(db, user, "org.read")
    rows = (
        db.execute(
            text("""
        SELECT id::text AS id, code, name, is_active, created_at
        FROM public.designations ORDER BY name LIMIT :limit
    """),
            {"limit": limit},
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.post("/designations", status_code=201)
def create_designation(
    payload: DesignationCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "org.manage")
    try:
        row = (
            db.execute(
                text("""
            INSERT INTO public.designations (name, code)
            VALUES (:name, :code) RETURNING *
        """),
                {"name": payload.name, "code": payload.code},
            )
            .mappings()
            .one()
        )
        _audit(db, str(user.id), "designations", str(row["id"]), "CREATE", dict(row))
        db.commit()
        return dict(row)
    except IntegrityError as exc:
        db.rollback()
        raise _integrity_message(
            exc,
            "Designation name or code already exists.",
            "Referenced record does not exist.",
        )
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(status_code=422, detail="Designation could not be created.")


# ---------- Posts ----------
@router.get("/posts")
def list_posts(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    limit: int = Query(200, ge=1, le=500),
):
    _guard_database(db)
    _require_permission(db, user, "org.read")
    rows = (
        db.execute(
            text("""
        SELECT p.id::text AS id, p.post_code, p.post_name, p.is_active,
               p.marking_abbreviation, p.department_id::text AS department_id,
               p.designation_id::text AS designation_id,
               p.current_employee_id::text AS current_employee_id,
               d.name AS department_name, dg.name AS designation_name,
               u.display_name AS current_employee_name
        FROM public.organization_posts p
        LEFT JOIN public.departments d ON d.id = p.department_id
        LEFT JOIN public.designations dg ON dg.id = p.designation_id
        LEFT JOIN public.users u ON u.id = p.current_employee_id
        ORDER BY p.post_name
        LIMIT :limit
    """),
            {"limit": limit},
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.post("/posts", status_code=201)
def create_post(
    payload: PostCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "org.manage")
    try:
        row = (
            db.execute(
                text("""
            INSERT INTO public.organization_posts
            (post_code, post_name, department_id, designation_id, parent_post_id, marking_abbreviation)
            VALUES (:code, :name, :dept, :desig, :parent, :abbr)
            RETURNING *
        """),
                {
                    "code": payload.post_code,
                    "name": payload.post_name,
                    "dept": payload.department_id,
                    "desig": payload.designation_id,
                    "parent": payload.parent_post_id,
                    "abbr": payload.marking_abbreviation,
                },
            )
            .mappings()
            .one()
        )
        _audit(
            db, str(user.id), "organization_posts", str(row["id"]), "CREATE", dict(row)
        )
        db.commit()
        return dict(row)
    except IntegrityError as exc:
        db.rollback()
        raise _integrity_message(
            exc,
            "Post code already exists.",
            "Selected department, designation, or parent post does not exist.",
        )
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(status_code=422, detail="Post could not be created.")


@router.patch("/posts/{post_id}")
def update_post(
    post_id: str,
    payload: PostUpdate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "org.manage")
    data = {k: v for k, v in payload.model_dump().items() if v is not None}
    if not data:
        raise HTTPException(status_code=400, detail="No valid fields to update.")
    data["id"] = post_id
    set_clause = ", ".join([f"{k} = :{k}" for k in data if k != "id"])
    try:
        db.execute(
            text(
                f"UPDATE public.organization_posts SET {set_clause}, updated_at=now() WHERE id=:id"
            ),
            data,
        )
        _audit(db, str(user.id), "organization_posts", post_id, "UPDATE", data)
        db.commit()
        return {"status": "updated"}
    except IntegrityError as exc:
        db.rollback()
        raise _integrity_message(
            exc, "Conflict.", "Selected current employee does not exist."
        )
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(status_code=422, detail="Post could not be updated.")


# ---------- Users (for assignment dropdown) ----------
@router.get("/users")
def list_users_for_assignment(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    limit: int = Query(200, ge=1, le=500),
):
    _guard_database(db)
    _require_permission(db, user, "org.read")
    rows = (
        db.execute(
            text("""
        SELECT id::text AS id, username, display_name, role, is_active
        FROM public.users ORDER BY display_name LIMIT :limit
    """),
            {"limit": limit},
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows], "count": len(rows)}


# ---------- User-Post Assignments ----------
@router.get("/assignments")
def list_assignments(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    active_only: bool = True,
    limit: int = Query(200, ge=1, le=500),
):
    _guard_database(db)
    _require_permission(db, user, "org.read")
    rows = (
        db.execute(
            text("""
        SELECT a.id::text AS id, a.assignment_type, a.valid_from, a.valid_to,
               a.user_id::text AS user_id, a.post_id::text AS post_id,
               u.display_name AS user_name, u.username,
               p.post_name, p.post_code
        FROM public.user_post_assignments a
        JOIN public.users u ON u.id = a.user_id
        JOIN public.organization_posts p ON p.id = a.post_id
        WHERE (CAST(:active AS boolean) = false OR a.valid_to IS NULL)
        ORDER BY u.display_name
        LIMIT :limit
    """),
            {"active": active_only, "limit": limit},
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.post("/assignments", status_code=201)
def create_assignment(
    payload: AssignmentCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "org.manage")
    if payload.assignment_type.upper() not in ASSIGNMENT_TYPES:
        raise HTTPException(
            status_code=422,
            detail=f"assignment_type must be one of: {', '.join(sorted(ASSIGNMENT_TYPES))}",
        )
    try:
        row = (
            db.execute(
                text("""
            INSERT INTO public.user_post_assignments
            (user_id, post_id, assignment_type, assigned_by_user_id)
            VALUES (:uid, :pid, :atype, :aby)
            RETURNING *
        """),
                {
                    "uid": payload.user_id,
                    "pid": payload.post_id,
                    "atype": payload.assignment_type.upper(),
                    "aby": str(user.id),
                },
            )
            .mappings()
            .one()
        )
        _audit(
            db,
            str(user.id),
            "user_post_assignments",
            str(row["id"]),
            "CREATE",
            dict(row),
        )
        db.commit()
        return dict(row)
    except IntegrityError as exc:
        db.rollback()
        raise _integrity_message(
            exc,
            "This user already holds this post (active assignment exists).",
            "Selected user or post does not exist.",
        )
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(status_code=422, detail="Assignment could not be created.")


@router.post("/assignments/{assignment_id}/end")
def end_assignment(
    assignment_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "org.manage")
    try:
        db.execute(
            text("""
            UPDATE public.user_post_assignments SET valid_to = now()
            WHERE id=:id AND valid_to IS NULL
        """),
            {"id": assignment_id},
        )
        _audit(
            db,
            str(user.id),
            "user_post_assignments",
            assignment_id,
            "END",
            {"valid_to": "now"},
        )
        db.commit()
        return {"status": "ended"}
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(status_code=422, detail="Assignment could not be ended.")

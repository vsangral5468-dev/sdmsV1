"""Dak marking / assignment API.

Assigns an incoming receipt (dak) to one or more posts with instructions,
priority and a due date. Each assignment creates a receipt_movements row
(the transfer record) and a work_tasks row (the work assignment).

Safety: guarded to smartdms_rebuild. Requires real posts, workflow actions and
priority levels to exist - this module never invents them.
"""

import json
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import get_db
from app.current_user import get_current_user

router = APIRouter(prefix="/api/marking", tags=["Dak Marking"])

EXPECTED_DATABASE = "smartdms_rebuild"


class MarkAssignment(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    to_post_id: str
    assigned_to_user_id: str | None = None
    action_id: str
    priority_id: str
    instructions: str | None = None
    due_at: datetime | None = None


class MarkReceiptRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    assignments: list[MarkAssignment] = Field(min_length=1)


def _guard_database(db: Session) -> None:
    name = db.execute(text("SELECT current_database()")).scalar_one()
    if name != EXPECTED_DATABASE:
        raise HTTPException(
            status_code=503,
            detail=f"Safety guard: expected {EXPECTED_DATABASE}; configured database is {name}. No marking operation performed.",
        )


def _require_permission(db: Session, user: Any, permission: str) -> None:
    """Check if user has permission based on their role."""
    user_role = db.execute(
        text("""
        SELECT role FROM public.users WHERE id = :uid AND is_active = TRUE
    """),
        {"uid": user.id},
    ).scalar_one_or_none()

    if not user_role:
        raise HTTPException(status_code=403, detail="Invalid user role")

    if user_role.lower() == "admin":
        return

    employee_perms = {
        "dak.read",
        "tasks.read_own",
        "tasks.update_own",
        "tasks.notes.create",
    }
    if permission not in employee_perms:
        raise HTTPException(status_code=403, detail=f"Missing permission: {permission}")


def _audit(
    db: Session, receipt_id: str, event_type: str, user_id: str, after: dict
) -> None:
    db.execute(
        text("""
        INSERT INTO public.receipt_audit_events
        (receipt_id, event_type, actor_user_id, event_at, after_data)
        VALUES (CAST(:rid AS uuid), :event, :actor, :at, CAST(:after AS jsonb))
    """),
        {
            "rid": receipt_id,
            "event": event_type,
            "actor": user_id,
            "at": datetime.now(UTC),
            "after": json.dumps(after, default=str),  # FIXED: Added default=str
        },
    )


@router.get("/lookups")
def marking_lookups(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "dak.read")

    posts = (
        db.execute(
            text("""
        SELECT id::text AS id, post_name, post_code
        FROM public.organization_posts WHERE is_active=true ORDER BY post_name
    """)
        )
        .mappings()
        .all()
    )

    actions = (
        db.execute(
            text("""
        SELECT id::text AS id, action_name
        FROM public.workflow_actions WHERE is_active=true ORDER BY action_name
    """)
        )
        .mappings()
        .all()
    )

    priorities = (
        db.execute(
            text("""
        SELECT id::text AS id, priority_name
        FROM public.priority_levels WHERE is_active=true ORDER BY sort_order
    """)
        )
        .mappings()
        .all()
    )

    return {
        "posts": [dict(r) for r in posts],
        "actions": [dict(r) for r in actions],
        "priorities": [dict(r) for r in priorities],
    }


@router.get("/receipts/{receipt_id}/movements")
def list_movements(
    receipt_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "dak.read")

    # FIXED: Added ::text casts to LEFT JOINs and WHERE clause
    rows = (
        db.execute(
            text("""
        SELECT m.id::text AS id, m.to_post_id, m.action_id, m.priority_id,
               m.assigned_at, m.due_at, m.instructions, m.movement_status,
               m.received_by_user_id, m.received_at, m.completed_at,
               p.post_name AS to_post_name,
               wa.action_name, pl.priority_name
        FROM public.receipt_movements m
        LEFT JOIN public.organization_posts p ON p.id::text = m.to_post_id
        LEFT JOIN public.workflow_actions wa ON wa.id::text = m.action_id
        LEFT JOIN public.priority_levels pl ON pl.id::text = m.priority_id
        WHERE m.receipt_id::text = :rid
        ORDER BY m.created_at DESC
    """),
            {"rid": receipt_id},
        )
        .mappings()
        .all()
    )

    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.post("/receipts/{receipt_id}/mark", status_code=201)
def mark_receipt(
    receipt_id: str,
    payload: MarkReceiptRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "dak.mark")

    receipt = (
        db.execute(
            text("SELECT id FROM public.document_receipts WHERE id::text=:id"),
            {"id": receipt_id},
        )
        .mappings()
        .first()
    )
    if not receipt:
        raise HTTPException(status_code=404, detail="Receipt not found")

    now = datetime.now(UTC)
    created = []

    try:
        for idx, a in enumerate(payload.assignments):
            post = db.execute(
                text(
                    "SELECT id FROM public.organization_posts WHERE id::text=:pid AND is_active=true"
                ),
                {"pid": a.to_post_id},
            ).scalar()
            if not post:
                raise HTTPException(
                    status_code=422,
                    detail=f"Assignment {idx + 1}: post not found or inactive.",
                )

            action = db.execute(
                text(
                    "SELECT id FROM public.workflow_actions WHERE id::text=:aid AND is_active=true"
                ),
                {"aid": a.action_id},
            ).scalar()
            if not action:
                raise HTTPException(
                    status_code=422,
                    detail=f"Assignment {idx + 1}: workflow action not found.",
                )

            priority = db.execute(
                text(
                    "SELECT id FROM public.priority_levels WHERE id::text=:prid AND is_active=true"
                ),
                {"prid": a.priority_id},
            ).scalar()
            if not priority:
                raise HTTPException(
                    status_code=422, detail=f"Assignment {idx + 1}: priority not found."
                )

            if not a.assigned_to_user_id:
                raise HTTPException(
                    status_code=422,
                    detail="You must select a user to assign this task to.",
                )

            priority_name = (
                db.execute(
                    text(
                        "SELECT priority_name FROM public.priority_levels WHERE id::text=:prid"
                    ),
                    {"prid": a.priority_id},
                ).scalar()
                or "NORMAL"
            )

            diary_number = (
                db.execute(
                    text(
                        "SELECT diary_number FROM public.document_receipts WHERE id::text=:id"
                    ),
                    {"id": receipt_id},
                ).scalar()
                or receipt_id
            )

            movement = (
                db.execute(
                    text("""
                INSERT INTO public.receipt_movements
                (receipt_id, to_post_id, sent_by_user_id, action_id, priority_id,
                 assigned_at, due_at, instructions, movement_status, created_at)
                VALUES (CAST(:rid AS uuid), CAST(:topost AS uuid), CAST(:sentby AS uuid), CAST(:action AS uuid), CAST(:priority AS uuid),
                        :assigned, :due, :instr, 'ASSIGNED', :created)
                RETURNING id::text AS id, to_post_id::text AS to_post_id, action_id::text AS action_id, 
                          priority_id::text AS priority_id, assigned_at, due_at, instructions, movement_status
            """),
                    {
                        "rid": receipt_id,
                        "topost": a.to_post_id,
                        "sentby": str(user.id),
                        "action": a.action_id,
                        "priority": a.priority_id,
                        "assigned": now,
                        "due": a.due_at,
                        "instr": a.instructions,
                        "created": now,
                    },
                )
                .mappings()
                .one()
            )

            task_number = f"TASK-{receipt_id[:8].upper()}-{now.strftime('%H%M%S')}"

            db.execute(
                text("""
                INSERT INTO public.work_tasks
                (task_number, receipt_id, title, instructions, priority, status,
                 assigned_to_user_id, assigned_by_user_id, created_by_user_id,
                 due_at, created_at, updated_at, row_version)
                VALUES 
                (:task_number, CAST(:receipt_id AS uuid), :title, :instructions, :priority, 'ASSIGNED',
                 CAST(:assigned_to AS uuid), CAST(:assigned_by AS uuid), CAST(:created_by AS uuid),
                 :due_at, now(), now(), 1)
            """),
                {
                    "task_number": task_number,
                    "receipt_id": receipt_id,
                    "title": f"Process Dak: {diary_number}",
                    "instructions": a.instructions
                    or f"Process the received correspondence {diary_number}.",
                    "priority": priority_name.upper()
                    if priority_name.upper() in ("LOW", "NORMAL", "HIGH", "URGENT")
                    else "NORMAL",
                    "assigned_to": a.assigned_to_user_id,
                    "assigned_by": str(user.id),
                    "created_by": str(user.id),
                    "due_at": a.due_at,
                },
            )

            created.append(dict(movement))

        _audit(
            db,
            receipt_id,
            "DAK_MARKED",
            str(user.id),
            {"assignments": len(payload.assignments)},
        )
        db.commit()
        return {"status": "marked", "movements": created, "count": len(created)}

    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(
            status_code=422, detail=f"Database constraint error: {e.orig!s}"
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=422, detail=f"Marking could not be saved: {e!s}"
        )

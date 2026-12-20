"""Task workbench API: the back-and-forth on marked dak tasks.

Builds on workflow_tasks created by the marking module. The assignee works the
task, raises queries, sends for check/final; the reviewer responds, requests
rework, and approves. Every message is a document_comments thread row and every
status change is audited to workflow_events.

Safety: guarded to smartdms_rebuild. Status changes follow a fixed transition map
so a task can never skip stages or be silently rewritten.
"""

import json
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import get_db
from app.current_user import get_current_user

router = APIRouter(prefix="/api/task-workbench", tags=["Task Workbench"])

EXPECTED_DATABASE = "smartdms_rebuild"

# Fixed lifecycle: current_status -> {allowed next statuses}
TRANSITIONS = {
    "ASSIGNED": {"WORKING"},
    "WORKING": {"QUERY_RAISED", "SENT_FOR_CHECK", "SENT_FOR_FINAL"},
    "QUERY_RAISED": {"WORKING"},
    "SENT_FOR_CHECK": {"REWORK_REQUESTED", "APPROVED", "REJECTED"},
    "REWORK_REQUESTED": {"WORKING"},
    "SENT_FOR_FINAL": {"APPROVED", "REJECTED"},
    "REJECTED": {"WORKING"},
    "APPROVED": set(),
}


class TaskCommentCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    comment_text: str = Field(min_length=1, max_length=8000)


class TaskTransition(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    new_status: str = Field(min_length=1, max_length=40)
    comment_text: str | None = Field(default=None, max_length=8000)


def _guard_database(db: Session) -> None:
    name = db.execute(text("SELECT current_database()")).scalar_one()
    if name != EXPECTED_DATABASE:
        raise HTTPException(
            status_code=503,
            detail=f"Safety guard: expected {EXPECTED_DATABASE}; configured database is {name}. No task operation performed.",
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


def _is_admin(db: Session, user_id: Any) -> bool:
    role = db.execute(
        text("SELECT role FROM public.users WHERE id=:uid"), {"uid": user_id}
    ).scalar()
    if role == "admin":
        return True
    hit = db.execute(
        text("""
        SELECT 1 FROM public.user_roles ur
        JOIN public.app_roles r ON r.id=ur.role_id AND r.is_active=true
        WHERE ur.user_id=:uid AND (r.role_code='admin' OR lower(r.role_name) LIKE '%admin%')
    """),
        {"uid": user_id},
    ).scalar()
    return hit is not None


def _audit(
    db: Session, task_id: str, event_type: str, user_id: str, after: dict
) -> None:
    payload = dict(after)
    payload["_actor_user_id"] = user_id
    db.execute(
        text("""
        INSERT INTO public.workflow_events
        (target_type, target_id, event_type, event_at, after_data)
        VALUES ('workflow_task', :tid, :event, :at, CAST(:after AS jsonb))
    """),
        {
            "tid": task_id,
            "event": event_type,
            "at": datetime.now(UTC),
            "after": json.dumps(payload, default=str),
        },
    )


def _task_or_404(db: Session, task_id: str):
    row = (
        db.execute(
            text("SELECT * FROM public.workflow_tasks WHERE id=:id"), {"id": task_id}
        )
        .mappings()
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Task not found")
    return row


def _require_task_access(db: Session, user: Any, task: Any) -> None:
    """Enforce assignment scope for every task-workbench object operation."""
    if _is_admin(db, user.id):
        return
    assigned = db.execute(
        text("""
            SELECT 1
            FROM public.user_post_assignments upa
            WHERE upa.user_id = CAST(:uid AS uuid)
              AND upa.post_id = :post_id
              AND upa.valid_to IS NULL
            LIMIT 1
        """),
        {"uid": str(user.id), "post_id": task["assigned_to_post_id"]},
    ).scalar()
    if not assigned:
        # Do not disclose whether another user's task identifier exists.
        raise HTTPException(status_code=404, detail="Task not found")


@router.get("/tasks")
def list_tasks(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    scope: str = "mine",
):
    _guard_database(db)
    if scope == "all":
        _require_permission(db, user, "tasks.review")
        clause = ""
        params: dict = {}
    else:
        clause = (
            "AND t.assigned_to_post_id IN ("
            "SELECT post_id FROM public.user_post_assignments "
            "WHERE user_id=CAST(:uid AS uuid) AND valid_to IS NULL)"
        )
        params = {"uid": str(user.id)}
    rows = (
        db.execute(
            text(f"""
        SELECT t.id, t.target_id, t.task_type, t.task_status, t.assigned_at,
               t.due_at, t.completed_at, t.task_remarks,
               t.assigned_to_post_id::text AS assigned_to_post_id,
               p.post_name AS assigned_post_name,
               r.diary_number, r.subject, r.document_title,
               pl.priority_name
        FROM public.workflow_tasks t
        LEFT JOIN public.organization_posts p ON p.id = t.assigned_to_post_id
        LEFT JOIN public.document_receipts r ON r.id = t.target_id AND t.target_type='receipt'
        LEFT JOIN public.priority_levels pl ON pl.id = t.priority_id
        WHERE t.target_type='receipt' {clause}
        ORDER BY t.assigned_at DESC
        LIMIT 200
    """),
            params,
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.get("/tasks/{task_id}")
def get_task(
    task_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    task = (
        db.execute(
            text("""
        SELECT t.id, t.target_id, t.task_type, t.task_status, t.assigned_at,
               t.due_at, t.completed_at, t.task_remarks,
               t.assigned_to_post_id::text AS assigned_to_post_id,
               p.post_name AS assigned_post_name,
               r.diary_number, r.subject, r.document_title, r.sender_name_snapshot,
               pl.priority_name
        FROM public.workflow_tasks t
        LEFT JOIN public.organization_posts p ON p.id = t.assigned_to_post_id
        LEFT JOIN public.document_receipts r ON r.id = t.target_id AND t.target_type='receipt'
        LEFT JOIN public.priority_levels pl ON pl.id = t.priority_id
        WHERE t.id=:id
    """),
            {"id": task_id},
        )
        .mappings()
        .first()
    )
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    _require_task_access(db, user, task)

    comments = (
        db.execute(
            text("""
        SELECT c.id, c.comment_text, c.created_at, c.created_by_user_id,
               u.display_name AS author_name
        FROM public.document_comments c
        LEFT JOIN public.users u ON u.id::text = c.created_by_user_id
        WHERE c.target_type='workflow_task' AND c.target_id=:tid
        ORDER BY c.created_at ASC
    """),
            {"tid": task_id},
        )
        .mappings()
        .all()
    )

    return {
        "task": dict(task),
        "comments": [dict(c) for c in comments],
        "allowed_next": sorted(TRANSITIONS.get(task["task_status"], set())),
    }


@router.post("/tasks/{task_id}/comments", status_code=201)
def add_comment(
    task_id: str,
    payload: TaskCommentCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "tasks.progress")
    task = _task_or_404(db, task_id)
    _require_task_access(db, user, task)
    now = datetime.now(UTC)
    try:
        row = (
            db.execute(
                text("""
            INSERT INTO public.document_comments
            (target_type, target_id, comment_text, created_by_user_id, created_at)
            VALUES ('workflow_task', :tid, :text, :uid, :at)
            RETURNING id, created_at
        """),
                {
                    "tid": task_id,
                    "text": payload.comment_text,
                    "uid": str(user.id),
                    "at": now,
                },
            )
            .mappings()
            .one()
        )
        _audit(
            db,
            task_id,
            "TASK_COMMENT_ADDED",
            str(user.id),
            {"length": len(payload.comment_text)},
        )
        db.commit()
        return dict(row)
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(status_code=422, detail="Comment could not be saved.")


@router.post("/tasks/{task_id}/transition")
def transition_task(
    task_id: str,
    payload: TaskTransition,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "tasks.progress")
    task = _task_or_404(db, task_id)
    _require_task_access(db, user, task)

    current = task["task_status"]
    new = payload.new_status.strip().upper()
    if new not in TRANSITIONS.get(current, set()):
        allowed = ", ".join(sorted(TRANSITIONS.get(current, set()))) or "none"
        raise HTTPException(
            status_code=409,
            detail=f"Cannot move a task from {current} to {new}. Allowed next: {allowed}.",
        )

    now = datetime.now(UTC)
    completed_at = now if new in ("APPROVED", "REJECTED") else None
    try:
        db.execute(
            text("""
            UPDATE public.workflow_tasks
            SET task_status=:status, completed_at=:completed
            WHERE id=:id
        """),
            {"status": new, "completed": completed_at, "id": task_id},
        )

        if payload.comment_text and payload.comment_text.strip():
            db.execute(
                text("""
                INSERT INTO public.document_comments
                (target_type, target_id, comment_text, created_by_user_id, created_at)
                VALUES ('workflow_task', :tid, :text, :uid, :at)
            """),
                {
                    "tid": task_id,
                    "text": payload.comment_text.strip(),
                    "uid": str(user.id),
                    "at": now,
                },
            )

        _audit(
            db,
            task_id,
            f"TASK_STATUS_{new}",
            str(user.id),
            {"from": current, "to": new},
        )
        db.commit()
        return {"status": new, "from": current}
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(status_code=422, detail="Task status could not be updated.")

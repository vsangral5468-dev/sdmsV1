from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import get_db
from app.current_user import get_current_user
from app.permissions import require_permissions
from app.config import settings

router = APIRouter(prefix="/api/tasks", tags=["Work Tasks"])

Priority = Literal["LOW", "NORMAL", "HIGH", "URGENT"]
TaskStatus = Literal[
    "ASSIGNED",
    "ACKNOWLEDGED",
    "IN_PROGRESS",
    "BLOCKED",
    "SUBMITTED",
    "RETURNED",
    "APPROVED",
    "CLOSED",
    "REJECTED",
]
NoteType = Literal["PROGRESS", "QUESTION", "BLOCKER", "RESPONSE", "REVIEW"]


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    instructions: str = Field(min_length=1, max_length=10000)
    assigned_to_user_id: UUID
    office_file_id: str = Field(min_length=1, max_length=100)
    receipt_id: str | None = Field(default=None, max_length=100)
    task_issued_by_contact_id: str = Field(min_length=1, max_length=100)
    priority: Priority = "NORMAL"
    due_at: datetime | None = None
    requires_evidence: bool = False


class NoteCreate(BaseModel):
    note_text: str = Field(min_length=1, max_length=10000)
    note_type: NoteType = "PROGRESS"


class StatusChange(BaseModel):
    action: Literal[
        "acknowledge",
        "start",
        "block",
        "submit",
        "resubmit",
        "return",
        "approve",
        "close",
        "park",
        "resume_review",
        "resume",
        "reject",
    ]
    reason: str | None = Field(default=None, max_length=4000)
    completion_remarks: str | None = Field(default=None, max_length=10000)
    submission_attachment_ids: list[UUID] = Field(default_factory=list, max_length=100)


class TaskReassign(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    assigned_to_user_id: UUID
    reason: str = Field(min_length=1, max_length=4000)


class AdminPrivateNoteCreate(BaseModel):
    note_text: str = Field(min_length=1, max_length=10000)


class AdminMessageCreate(BaseModel):
    note_text: str = Field(min_length=1, max_length=10000)
    note_type: Literal["QUESTION", "RESPONSE"] = "RESPONSE"


def _notify_user(db: Session, recipient_id: UUID, task_id: UUID, kind: str, title: str, body: str, dedupe_key: str) -> None:
    db.execute(
        text("""
            INSERT INTO public.notifications
                (id, recipient_user_id, task_id, notification_type, title, body, dedupe_key, scheduled_at, created_at)
            VALUES (gen_random_uuid(), :recipient, :task_id, :kind, :title, :body, :dedupe_key, now(), now())
            ON CONFLICT (dedupe_key) DO NOTHING
        """),
        {"recipient": recipient_id, "task_id": task_id, "kind": kind, "title": title, "body": body, "dedupe_key": dedupe_key},
    )


def _notify_admins(db: Session, task_id: UUID, kind: str, title: str, body: str, dedupe_key: str) -> None:
    db.execute(
        text("""
            INSERT INTO public.notifications
                (id, recipient_user_id, task_id, notification_type, title, body, dedupe_key, scheduled_at, created_at)
            SELECT gen_random_uuid(), u.id, :task_id, :kind, :title, :body,
                   'admin:' || u.id::text || ':' || :dedupe_key, now(), now()
            FROM public.users u
            WHERE u.is_active = TRUE
              AND (
                  lower(u.role) IN ('admin', 'system_admin', 'super_admin')
                  OR EXISTS (
                      SELECT 1 FROM public.user_roles ur
                      JOIN public.app_roles r ON r.id = ur.role_id AND r.is_active = TRUE
                      WHERE ur.user_id = u.id
                        AND upper(r.role_code) IN ('ADMIN', 'SYSTEM_ADMIN', 'SUPER_ADMIN')
                  )
              )
            ON CONFLICT (dedupe_key) DO NOTHING
        """),
        {"task_id": task_id, "kind": kind, "title": title, "body": body, "dedupe_key": dedupe_key},
    )


def _permissions_for_role(user_role: str | None, has_admin_role: bool = False) -> set[str]:
    """Resolve task permissions consistently for legacy and RBAC Admin assignments."""
    normalized_role = (user_role or "").strip().lower()
    if has_admin_role or normalized_role in {"admin", "system_admin", "super_admin"}:
        return {
            "tasks.read_all",
            "tasks.assign",
            "tasks.review",
            "tasks.close",
            "tasks.read_own",
            "tasks.update_own",
            "tasks.notes.create",
            "dak.read",
            "dak.mark",
        }
    if not normalized_role:
        return set()
    return {"tasks.read_own", "tasks.update_own", "tasks.notes.create", "dak.read"}


def _permission_codes(db: Session, user_id: UUID) -> set[str]:
    row = db.execute(
        text("""
            SELECT u.role,
                   EXISTS (
                       SELECT 1
                       FROM public.user_roles ur
                       JOIN public.app_roles r
                         ON r.id = ur.role_id AND r.is_active = TRUE
                       WHERE ur.user_id = u.id
                         AND upper(r.role_code) IN ('ADMIN', 'SYSTEM_ADMIN', 'SUPER_ADMIN')
                   ) AS has_admin_role
            FROM public.users u
            WHERE u.id = :user_id AND u.is_active = TRUE
        """),
        {"user_id": user_id},
    ).mappings().first()
    if not row:
        return set()
    return _permissions_for_role(row["role"], bool(row["has_admin_role"]))


def _task_or_404(db: Session, task_id: UUID):
    row = (
        db.execute(
            text("""
        SELECT t.id, t.task_number, t.office_file_id,
               f.file_number AS office_file_number, f.file_title AS office_file_title,
               f.pertains_to_name_snapshot AS file_pertains_to_name,
               t.task_issued_by_contact_id, issuer.contact_name AS task_issued_by_name,
               COALESCE(issuer.identity_scope, 'EXTERNAL') AS task_issued_by_identity_scope,
               t.receipt_id, t.title, t.instructions, t.priority, t.status,
               t.assigned_to_user_id, t.assigned_by_user_id, t.created_by_user_id, t.due_at,
               t.submitted_at, t.reviewed_at, t.closed_at, t.requires_evidence,
               t.created_at, t.updated_at, t.row_version
        FROM public.work_tasks t
        LEFT JOIN public.office_files f ON f.id::text = t.office_file_id::text
        LEFT JOIN public.contacts issuer ON issuer.id::text = t.task_issued_by_contact_id::text
        WHERE t.id = :task_id
    """),
            {"task_id": task_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Task not found")
    return dict(row)



def _ensure_task_writes_enabled(db: Session) -> None:
    """Fail closed for every Work Tasks mutation outside the explicitly approved test DB."""
    database_name = db.execute(text("SELECT current_database()")).scalar_one()
    if not settings.task_writes_enabled:
        raise HTTPException(status_code=503, detail="Task writes are disabled by configuration")
    if database_name != settings.task_writes_database:
        raise HTTPException(
            status_code=503,
            detail=f"Task writes are enabled only for the explicitly configured database ({settings.task_writes_database})",
        )
    if database_name in settings.protected_database_names:
        raise HTTPException(status_code=503, detail="Task writes are blocked for a protected database")


def _can_access(task: dict, user_id: UUID, permissions: set[str]) -> bool:
    # Ordinary users are scoped strictly to tasks assigned to them.
    # Assigners/reviewers retain organisation-wide access only through read_all.
    return (
        "tasks.read_all" in permissions
        or str(task["assigned_to_user_id"]) == str(user_id)
    )


def _require_access(task: dict, user_id: UUID, permissions: set[str]) -> None:
    if not _can_access(task, user_id, permissions):
        raise HTTPException(status_code=403, detail="You cannot access this task")



def _is_admin_user(db: Session, user_id: UUID) -> bool:
    return bool(db.execute(
        text("""
            SELECT EXISTS (
                SELECT 1 FROM public.users
                WHERE id = :uid AND is_active = TRUE
                  AND lower(role) IN ('admin', 'system_admin', 'super_admin')
            ) OR EXISTS (
                SELECT 1
                FROM public.user_roles ur
                JOIN public.app_roles r ON r.id = ur.role_id AND r.is_active = TRUE
                WHERE ur.user_id = :uid
                  AND upper(r.role_code) IN ('ADMIN', 'SYSTEM_ADMIN', 'SUPER_ADMIN')
            )
        """),
        {"uid": user_id},
    ).scalar_one())


@router.get("/creation-options")
def task_creation_options(
    q: str | None = Query(default=None, max_length=200),
    office_file_id: str | None = Query(default=None, max_length=100),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Admin-only lookups for the Work Tasks create form; does not mutate DAK or file records."""
    if not _is_admin_user(db, user.id):
        raise HTTPException(status_code=403, detail="Only Admin can create and assign tasks")
    pattern = f"%{q or ''}%"
    files = db.execute(text("""
        SELECT f.id::text AS id, f.file_number, f.file_title,
               COALESCE(f.pertains_to_type, 'NONE') AS pertains_to_type,
               f.pertains_to_contact_id::text AS pertains_to_contact_id,
               f.pertains_to_unit_id,
               f.pertains_to_name_snapshot AS pertains_to_name,
               f.pertains_to_rank_snapshot AS pertains_to_rank,
               f.pertains_to_org_snapshot AS pertains_to_organization
        FROM public.office_files f
        WHERE f.file_status = 'ACTIVE'
          AND (CAST(:q AS text) = '' OR f.file_number ILIKE :pattern OR f.file_title ILIKE :pattern)
        ORDER BY f.file_number DESC
        LIMIT 200
    """), {"q": q or "", "pattern": pattern}).mappings().all()
    contacts = db.execute(text("""
        SELECT id::text AS id, contact_name, COALESCE(identity_scope, 'EXTERNAL') AS identity_scope,
               designation, COALESCE(organization, organization_name) AS organization
        FROM public.contacts
        WHERE is_active = TRUE
        ORDER BY contact_name
        LIMIT 500
    """)).mappings().all()
    receipts = []
    if office_file_id:
        file_exists = db.execute(text("""
            SELECT 1 FROM public.office_files
            WHERE id::text = :file_id AND file_status = 'ACTIVE'
        """), {"file_id": office_file_id}).scalar_one_or_none()
        if file_exists is None:
            raise HTTPException(status_code=422, detail="Selected Office File does not exist or is inactive")
        receipts = db.execute(text("""
            SELECT id::text AS id, diary_number, document_title, subject,
                   office_file_id::text AS office_file_id
            FROM public.document_receipts
            WHERE office_file_id::text = :file_id
            ORDER BY created_at DESC NULLS LAST, diary_number DESC
        """), {"file_id": office_file_id}).mappings().all()
    return {
        "files": [dict(row) for row in files],
        "contacts": [dict(row) for row in contacts],
        "receipts": [dict(row) for row in receipts],
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def assign_task(
    payload: TaskCreate,
    user=Depends(require_permissions("tasks.assign")),
    db: Session = Depends(get_db),
):
    if not _is_admin_user(db, user.id):
        raise HTTPException(status_code=403, detail="Only Admin can create and assign tasks")

    database_name = db.execute(text("SELECT current_database()")).scalar_one()
    if not settings.task_writes_enabled:
        raise HTTPException(status_code=503, detail="Task writes are disabled by configuration")
    if database_name != settings.task_writes_database:
        raise HTTPException(
            status_code=503,
            detail=f"Task writes are enabled only for the explicitly configured database ({settings.task_writes_database})",
        )
    if database_name in settings.protected_database_names:
        raise HTTPException(status_code=503, detail="Task writes are blocked for a protected database")

    assignee = db.execute(
        text("""
        SELECT id FROM public.users WHERE id = :user_id AND is_active = TRUE
    """),
        {"user_id": payload.assigned_to_user_id},
    ).scalar_one_or_none()
    if assignee is None:
        raise HTTPException(
            status_code=422, detail="Assigned user does not exist or is inactive"
        )

    office_file = db.execute(
        text("""
            SELECT id FROM public.office_files
            WHERE id::text = :file_id AND file_status = 'ACTIVE'
        """),
        {"file_id": payload.office_file_id},
    ).scalar_one_or_none()
    if office_file is None:
        raise HTTPException(status_code=422, detail="Selected Office File does not exist or is inactive")

    issuer = db.execute(
        text("""
            SELECT id FROM public.contacts
            WHERE id::text = :contact_id AND is_active = TRUE
              AND COALESCE(identity_scope, 'EXTERNAL') IN ('INTERNAL', 'EXTERNAL')
        """),
        {"contact_id": payload.task_issued_by_contact_id},
    ).scalar_one_or_none()
    if issuer is None:
        raise HTTPException(status_code=422, detail="Task Issued By contact does not exist or is inactive")

    if payload.receipt_id is not None:
        receipt_file_id = db.execute(
            text("""
                SELECT office_file_id::text
                FROM public.document_receipts
                WHERE id::text = :receipt_id
            """),
            {"receipt_id": payload.receipt_id},
        ).scalar_one_or_none()
        if receipt_file_id is None:
            raise HTTPException(status_code=422, detail="Selected DAK does not exist")
        if receipt_file_id != payload.office_file_id:
            raise HTTPException(status_code=422, detail="Selected DAK does not belong to the selected Office File")

    due_at = payload.due_at
    if due_at is not None and due_at.tzinfo is None:
        raise HTTPException(
            status_code=422, detail="due_at must include a timezone offset"
        )

    try:
        task_id = db.execute(
            text("""
            INSERT INTO public.work_tasks
                (office_file_id, task_issued_by_contact_id, receipt_id,
                 title, instructions, priority, status,
                 assigned_to_user_id, assigned_by_user_id, created_by_user_id,
                 due_at, requires_evidence, created_at, updated_at, row_version)
            VALUES
                (:office_file_id, :issuer_contact_id, :receipt_id,
                 :title, :instructions, :priority, 'ASSIGNED',
                 :assigned_to, :assigned_by, :created_by,
                 :due_at, :requires_evidence, now(), now(), 1)
            RETURNING id
        """),
            {
                "office_file_id": payload.office_file_id,
                "issuer_contact_id": payload.task_issued_by_contact_id,
                "receipt_id": payload.receipt_id,
                "title": payload.title.strip(),
                "instructions": payload.instructions.strip(),
                "priority": payload.priority,
                "assigned_to": payload.assigned_to_user_id,
                "assigned_by": user.id,
                "created_by": user.id,
                "due_at": due_at,
                "requires_evidence": payload.requires_evidence,
            },
        ).scalar_one()

        db.execute(
            text("""
            INSERT INTO public.work_task_events
                (task_id, actor_user_id, event_type, to_status, event_details, created_at)
            VALUES (:task_id, :actor_id, 'TASK_ASSIGNED', 'ASSIGNED',
                    CAST(:details AS jsonb), now())
        """),
            {
                "task_id": task_id,
                "actor_id": user.id,
                "details": (
                    '{"priority":"'
                    + payload.priority
                    + '","assignee":"'
                    + str(payload.assigned_to_user_id)
                    + '"}'
                ),
            },
        )
        _notify_user(
            db, payload.assigned_to_user_id, task_id, "TASK_ASSIGNED",
            "A new task has been assigned to you", payload.title.strip(),
            f"task:{task_id}:assigned",
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return _task_or_404(db, task_id)


@router.get("")
def list_tasks(
    assigned_to_me: bool = Query(default=False),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    permissions = _permission_codes(db, user.id)
    if not ({"tasks.read_all", "tasks.read_own"} & permissions):
        raise HTTPException(status_code=403, detail="Missing task read permission")

    if assigned_to_me:
        rows = (
            db.execute(
                text("""
            SELECT id, task_number, office_file_id, task_issued_by_contact_id,
                   receipt_id, title, instructions, priority, status,
                   assigned_to_user_id, assigned_by_user_id, due_at, submitted_at,
                   reviewed_at, closed_at, created_at, updated_at, row_version
            FROM public.work_tasks
            WHERE assigned_to_user_id = :user_id
            ORDER BY CASE WHEN due_at IS NULL THEN 1 ELSE 0 END, due_at, created_at DESC
        """),
                {"user_id": user.id},
            )
            .mappings()
            .all()
        )
    elif "tasks.read_all" in permissions:
        rows = (
            db.execute(
                text("""
            SELECT id, task_number, office_file_id, task_issued_by_contact_id,
                   receipt_id, title, instructions, priority, status,
                   assigned_to_user_id, assigned_by_user_id, due_at, submitted_at,
                   reviewed_at, closed_at, created_at, updated_at, row_version
            FROM public.work_tasks
            ORDER BY CASE WHEN due_at IS NULL THEN 1 ELSE 0 END, due_at, created_at DESC
        """)
            )
            .mappings()
            .all()
        )
    else:
        rows = (
            db.execute(
                text("""
            SELECT id, task_number, office_file_id, task_issued_by_contact_id,
                   receipt_id, title, instructions, priority, status,
                   assigned_to_user_id, assigned_by_user_id, due_at, submitted_at,
                   reviewed_at, closed_at, created_at, updated_at, row_version
            FROM public.work_tasks
            WHERE assigned_to_user_id = :user_id
            ORDER BY CASE WHEN due_at IS NULL THEN 1 ELSE 0 END, due_at, created_at DESC
        """),
                {"user_id": user.id},
            )
            .mappings()
            .all()
        )
    return {"items": [dict(row) for row in rows], "count": len(rows)}


@router.get("/approval-queue")
def list_task_approval_queue(
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return submitted work awaiting an authorised admin review."""
    permissions = _permission_codes(db, user.id)
    if "tasks.review" not in permissions:
        raise HTTPException(status_code=403, detail="Missing task review permission")
    rows = db.execute(
        text("""
            SELECT t.id, t.task_number, t.receipt_id, t.title, t.priority, t.status,
                   t.assigned_to_user_id, u.display_name AS assignee_name,
                   u.username AS assignee_username, t.assigned_by_user_id,
                   t.due_at, t.submitted_at, t.created_at,
                   dr.diary_number, dr.subject AS dak_subject
            FROM public.work_tasks t
            JOIN public.users u ON u.id = t.assigned_to_user_id
            LEFT JOIN public.document_receipts dr ON dr.id = t.receipt_id
            WHERE t.status = 'SUBMITTED'
            ORDER BY t.submitted_at ASC NULLS LAST, t.created_at ASC
        """)
    ).mappings().all()
    return {"items": [dict(row) for row in rows], "count": len(rows)}


@router.get("/summary")
def task_summary(
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Permission-scoped dashboard aggregates based on live task records."""
    permissions = _permission_codes(db, user.id)
    if not ({"tasks.read_all", "tasks.read_own"} & permissions):
        raise HTTPException(status_code=403, detail="Missing task read permission")
    scope = "" if "tasks.read_all" in permissions else "WHERE assigned_to_user_id = :user_id"
    params = {} if not scope else {"user_id": user.id}
    row = db.execute(
        text(f"""
            SELECT
                COUNT(*)::int AS total,
                COUNT(*) FILTER (WHERE status IN ('ASSIGNED','ACKNOWLEDGED'))::int AS pending,
                COUNT(*) FILTER (WHERE status IN ('IN_PROGRESS','BLOCKED','RETURNED'))::int AS in_progress,
                COUNT(*) FILTER (WHERE status IN ('APPROVED','CLOSED'))::int AS completed,
                COUNT(*) FILTER (WHERE status = 'SUBMITTED')::int AS awaiting_review,
                COUNT(*) FILTER (
                    WHERE due_at < now() AND status NOT IN ('APPROVED','CLOSED','REJECTED')
                )::int AS overdue,
                COUNT(*) FILTER (
                    WHERE (due_at AT TIME ZONE 'Asia/Kolkata')::date =
                          (now() AT TIME ZONE 'Asia/Kolkata')::date
                      AND status NOT IN ('APPROVED','CLOSED','REJECTED')
                )::int AS due_today,
                COUNT(*) FILTER (
                    WHERE (due_at AT TIME ZONE 'Asia/Kolkata')::date >
                          (now() AT TIME ZONE 'Asia/Kolkata')::date
                      AND (due_at AT TIME ZONE 'Asia/Kolkata')::date <=
                          (now() AT TIME ZONE 'Asia/Kolkata')::date + 7
                      AND status NOT IN ('APPROVED','CLOSED','REJECTED')
                )::int AS upcoming
            FROM public.work_tasks
            {scope}
        """),
        params,
    ).mappings().one()
    data = dict(row)
    data["completion_percent"] = (
        round(data["completed"] * 100 / data["total"], 1)
        if data["total"] else 0.0
    )
    data["scope"] = "all" if "tasks.read_all" in permissions else "assigned_to_me"
    return data


@router.get("/response-metrics")
def response_metrics(user=Depends(get_current_user), db: Session = Depends(get_db)):
    """Admin-only response analytics using actual QUESTION/RESPONSE timestamps."""
    permissions = _permission_codes(db, user.id)
    if "tasks.review" not in permissions:
        raise HTTPException(status_code=403, detail="Admin task permission required")
    import os
    try:
        target_hours = max(1, min(720, int(os.getenv("SMARTDMS_RESPONSE_SLA_HOURS", "24"))))
    except ValueError:
        target_hours = 24
    row = db.execute(
        text("""
            WITH questions AS (
                SELECT q.id, q.task_id, q.author_user_id, q.created_at,
                       (
                           lower(qu.role) IN ('admin','system_admin','super_admin')
                           OR EXISTS (
                               SELECT 1 FROM public.user_roles qur
                               JOIN public.app_roles qar ON qar.id = qur.role_id AND qar.is_active = TRUE
                               WHERE qur.user_id = qu.id
                                 AND upper(qar.role_code) IN ('ADMIN','SYSTEM_ADMIN','SUPER_ADMIN')
                           )
                       ) AS author_is_admin
                FROM public.work_task_notes q
                JOIN public.users qu ON qu.id = q.author_user_id
                WHERE q.note_type = 'QUESTION'
            ),
            paired AS (
                SELECT q.*, response.created_at AS responded_at,
                       EXTRACT(EPOCH FROM (response.created_at - q.created_at)) / 3600.0 AS response_hours
                FROM questions q
                LEFT JOIN LATERAL (
                    SELECT r.created_at
                    FROM public.work_task_notes r
                    JOIN public.users ru ON ru.id = r.author_user_id
                    WHERE r.task_id = q.task_id AND r.note_type = 'RESPONSE'
                      AND r.created_at > q.created_at AND r.author_user_id <> q.author_user_id
                      AND (
                        (q.author_is_admin AND NOT (
                            lower(ru.role) IN ('admin','system_admin','super_admin')
                            OR EXISTS (
                                SELECT 1 FROM public.user_roles rru
                                JOIN public.app_roles rra ON rra.id = rru.role_id AND rra.is_active = TRUE
                                WHERE rru.user_id = ru.id
                                  AND upper(rra.role_code) IN ('ADMIN','SYSTEM_ADMIN','SUPER_ADMIN')
                            )
                        ))
                        OR (NOT q.author_is_admin AND (
                            lower(ru.role) IN ('admin','system_admin','super_admin')
                            OR EXISTS (
                                SELECT 1 FROM public.user_roles rru
                                JOIN public.app_roles rra ON rra.id = rru.role_id AND rra.is_active = TRUE
                                WHERE rru.user_id = ru.id
                                  AND upper(rra.role_code) IN ('ADMIN','SYSTEM_ADMIN','SUPER_ADMIN')
                            )
                        ))
                      )
                    ORDER BY r.created_at, r.id LIMIT 1
                ) response ON TRUE
            )
            SELECT COUNT(*)::int AS questions,
                   COUNT(*) FILTER (WHERE responded_at IS NOT NULL)::int AS responded,
                   COUNT(*) FILTER (WHERE responded_at IS NULL)::int AS unanswered,
                   COUNT(*) FILTER (WHERE responded_at IS NOT NULL AND response_hours <= :target_hours)::int AS responded_on_time,
                   COUNT(*) FILTER (WHERE responded_at IS NOT NULL AND response_hours > :target_hours)::int AS responded_late,
                   ROUND(AVG(response_hours) FILTER (WHERE responded_at IS NOT NULL)::numeric, 2) AS average_response_hours,
                   COUNT(*) FILTER (WHERE responded_at IS NULL AND NOT author_is_admin)::int AS awaiting_admin_response,
                   COUNT(*) FILTER (WHERE responded_at IS NULL AND author_is_admin)::int AS awaiting_user_response
            FROM paired
        """),
        {"target_hours": target_hours},
    ).mappings().one()
    result = dict(row)
    result["response_target_hours"] = target_hours
    result["response_target_basis"] = "elapsed hours; weekends and holidays are not excluded"
    breakdown = db.execute(
        text("""
            WITH questions AS (
                SELECT q.id, q.task_id, q.author_user_id, q.created_at,
                       (
                           lower(qu.role) IN ('admin','system_admin','super_admin')
                           OR EXISTS (
                               SELECT 1 FROM public.user_roles qur
                               JOIN public.app_roles qar ON qar.id = qur.role_id AND qar.is_active = TRUE
                               WHERE qur.user_id = qu.id
                                 AND upper(qar.role_code) IN ('ADMIN','SYSTEM_ADMIN','SUPER_ADMIN')
                           )
                       ) AS author_is_admin
                FROM public.work_task_notes q
                JOIN public.users qu ON qu.id = q.author_user_id
                WHERE q.note_type = 'QUESTION'
            ),
            paired AS (
                SELECT q.*, response.created_at AS responded_at,
                       EXTRACT(EPOCH FROM (response.created_at - q.created_at)) / 3600.0 AS response_hours
                FROM questions q
                LEFT JOIN LATERAL (
                    SELECT r.created_at
                    FROM public.work_task_notes r
                    JOIN public.users ru ON ru.id = r.author_user_id
                    WHERE r.task_id = q.task_id AND r.note_type = 'RESPONSE'
                      AND r.created_at > q.created_at AND r.author_user_id <> q.author_user_id
                      AND (
                        (q.author_is_admin AND NOT (
                            lower(ru.role) IN ('admin','system_admin','super_admin')
                            OR EXISTS (
                                SELECT 1 FROM public.user_roles rru
                                JOIN public.app_roles rra ON rra.id = rru.role_id AND rra.is_active = TRUE
                                WHERE rru.user_id = ru.id
                                  AND upper(rra.role_code) IN ('ADMIN','SYSTEM_ADMIN','SUPER_ADMIN')
                            )
                        ))
                        OR (NOT q.author_is_admin AND (
                            lower(ru.role) IN ('admin','system_admin','super_admin')
                            OR EXISTS (
                                SELECT 1 FROM public.user_roles rru
                                JOIN public.app_roles rra ON rra.id = rru.role_id AND rra.is_active = TRUE
                                WHERE rru.user_id = ru.id
                                  AND upper(rra.role_code) IN ('ADMIN','SYSTEM_ADMIN','SUPER_ADMIN')
                            )
                        ))
                      )
                    ORDER BY r.created_at, r.id LIMIT 1
                ) response ON TRUE
            )
            SELECT t.id AS task_id, t.task_number, t.title,
                   t.assigned_to_user_id, u.display_name AS assignee_name,
                   COUNT(*)::int AS questions,
                   COUNT(*) FILTER (WHERE p.responded_at IS NULL)::int AS unanswered,
                   COUNT(*) FILTER (WHERE p.responded_at IS NOT NULL AND p.response_hours <= :target_hours)::int AS on_time,
                   COUNT(*) FILTER (WHERE p.responded_at IS NOT NULL AND p.response_hours > :target_hours)::int AS late,
                   ROUND(AVG(p.response_hours) FILTER (WHERE p.responded_at IS NOT NULL)::numeric, 2) AS average_response_hours
            FROM paired p
            JOIN public.work_tasks t ON t.id = p.task_id
            JOIN public.users u ON u.id = t.assigned_to_user_id
            GROUP BY t.id, t.task_number, t.title, t.assigned_to_user_id, u.display_name
            ORDER BY unanswered DESC, late DESC, t.created_at DESC
            LIMIT 100
        """),
        {"target_hours": target_hours},
    ).mappings().all()
    result["by_task"] = [dict(item) for item in breakdown]
    return result


@router.get("/{task_id}")
def get_task(
    task_id: UUID,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = _task_or_404(db, task_id)
    permissions = _permission_codes(db, user.id)
    _require_access(task, user.id, permissions)
    notes = (
        db.execute(
            text("""
        SELECT n.id, n.author_user_id, u.username AS author_username,
               n.note_text, n.note_type, n.created_at
        FROM public.work_task_notes n
        JOIN public.users u ON u.id = n.author_user_id
        WHERE n.task_id = :task_id
        ORDER BY n.created_at, n.id
    """),
            {"task_id": task_id},
        )
        .mappings()
        .all()
    )
    events = (
        db.execute(
            text("""
        SELECT e.id, e.actor_user_id, u.username AS actor_username, e.event_type,
               e.from_status, e.to_status, e.event_details, e.created_at
        FROM public.work_task_events e
        JOIN public.users u ON u.id = e.actor_user_id
        WHERE e.task_id = :task_id
          AND (:include_private = TRUE OR e.event_type <> 'ADMIN_PRIVATE_NOTE')
        ORDER BY e.created_at, e.id
    """),
            {"task_id": task_id, "include_private": "tasks.review" in permissions},
        )
        .mappings()
        .all()
    )
    task["notes"] = [dict(row) for row in notes]
    task["events"] = [dict(row) for row in events]
    submissions = db.execute(
        text("""
            SELECT s.id, s.submission_number, s.submitted_by_user_id,
                   u.username AS submitted_by_username, s.completion_remarks,
                   s.created_at, s.reviewed_by_user_id, reviewer.username AS reviewer_username,
                   s.review_action, s.review_reason, s.reviewed_at,
                   COALESCE(
                       jsonb_agg(
                           jsonb_build_object(
                               'task_attachment_id', ta.id,
                               'document_asset_id', ta.document_asset_id,
                               'original_filename', cd.original_filename,
                               'mime_type', cd.mime_type,
                               'file_size_bytes', cd.file_size_bytes,
                               'open_path', '/api/ingestion/files/' || ta.document_asset_id::text
                           ) ORDER BY ta.created_at, ta.id
                       ) FILTER (WHERE ta.id IS NOT NULL),
                       '[]'::jsonb
                   ) AS attachments
            FROM public.work_task_submissions s
            JOIN public.users u ON u.id = s.submitted_by_user_id
            LEFT JOIN public.users reviewer ON reviewer.id = s.reviewed_by_user_id
            LEFT JOIN public.work_task_submission_files sf ON sf.submission_id = s.id
            LEFT JOIN public.task_attachments ta ON ta.id = sf.task_attachment_id
            LEFT JOIN public.central_documents cd ON cd.id::text = ta.document_asset_id::text
            WHERE s.task_id = :task_id
            GROUP BY s.id, u.username, reviewer.username
            ORDER BY s.submission_number
        """),
        {"task_id": task_id},
    ).mappings().all()
    task["submissions"] = [dict(row) for row in submissions]
    task["review_parked"] = bool(
        "tasks.review" in permissions
        and task["status"] == "BLOCKED"
        and db.execute(
            text("""
                SELECT event_type
                FROM public.work_task_events
                WHERE task_id = :task_id AND to_status IS NOT NULL
                ORDER BY created_at DESC, id DESC
                LIMIT 1
            """),
            {"task_id": task_id},
        ).scalar_one_or_none() == "PARKED_FOR_LATER"
    )

    # Private admin notes live in workflow events so no schema change is needed.
    # They are never returned to employees.
    if "tasks.review" in permissions:
        private_notes = (
            db.execute(
                text("""
                SELECT e.id, e.actor_user_id, u.username AS actor_username,
                       e.event_details->>'note_text' AS note_text, e.created_at
                FROM public.work_task_events e
                JOIN public.users u ON u.id = e.actor_user_id
                WHERE e.task_id = :task_id
                  AND e.event_type = 'ADMIN_PRIVATE_NOTE'
                ORDER BY e.created_at, e.id
                """),
                {"task_id": task_id},
            )
            .mappings()
            .all()
        )
        task["private_notes"] = [dict(row) for row in private_notes]
    return task


@router.post("/{task_id}/notes", status_code=status.HTTP_201_CREATED)
def add_task_note(
    task_id: UUID,
    payload: NoteCreate,
    user=Depends(require_permissions("tasks.notes.create")),
    db: Session = Depends(get_db),
):
    task = _task_or_404(db, task_id)
    permissions = _permission_codes(db, user.id)
    _require_access(task, user.id, permissions)
    _ensure_task_writes_enabled(db)
    # An Admin assigned to their own task works as the assignee and may add
    # ordinary task progress notes. Admin-only private notes remain separate.
    if str(task["assigned_to_user_id"]) != str(user.id) and "tasks.review" in permissions:
        raise HTTPException(
            status_code=403,
            detail="Admins may add employee-work notes only when assigned to this task",
        )

    if task["status"] in ("APPROVED", "CLOSED", "REJECTED"):
        raise HTTPException(
            status_code=409,
            detail="Notes cannot be added to an approved, rejected or closed task",
        )

    try:
        note = (
            db.execute(
                text("""
            INSERT INTO public.work_task_notes
                (task_id, author_user_id, note_text, note_type, created_at)
            VALUES (:task_id, :author_id, :note_text, :note_type, now())
            RETURNING id, task_id, author_user_id, note_text, note_type, created_at
        """),
                {
                    "task_id": task_id,
                    "author_id": user.id,
                    "note_text": payload.note_text.strip(),
                    "note_type": payload.note_type,
                },
            )
            .mappings()
            .one()
        )
        db.execute(
            text("""
            INSERT INTO public.work_task_events
                (task_id, actor_user_id, event_type, event_details, created_at)
            VALUES (:task_id, :actor_id, 'NOTE_ADDED',
                    CAST(:details AS jsonb), now())
        """),
            {
                "task_id": task_id,
                "actor_id": user.id,
                "details": '{"note_type":"' + payload.note_type + '"}',
            },
        )
        if payload.note_type in ("QUESTION", "RESPONSE"):
            _notify_admins(
                db, task_id, "TASK_USER_MESSAGE", "New task question or response",
                payload.note_text.strip(), f"task:{task_id}:user-note:{note['id']}",
            )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return dict(note)


@router.post("/{task_id}/admin-messages", status_code=status.HTTP_201_CREATED)
def add_admin_message(
    task_id: UUID,
    payload: AdminMessageCreate,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = _task_or_404(db, task_id)
    permissions = _permission_codes(db, user.id)
    _require_access(task, user.id, permissions)
    _ensure_task_writes_enabled(db)
    if "tasks.review" not in permissions:
        raise HTTPException(status_code=403, detail="Admin task permission required")
    if task["status"] in ("APPROVED", "CLOSED", "REJECTED"):
        raise HTTPException(status_code=409, detail="Task is already finalized")
    try:
        note = db.execute(
            text("""
                INSERT INTO public.work_task_notes
                    (task_id, author_user_id, note_text, note_type, created_at)
                VALUES (:task_id, :author_id, :note_text, :note_type, now())
                RETURNING id, task_id, author_user_id, note_text, note_type, created_at
            """),
            {"task_id": task_id, "author_id": user.id, "note_text": payload.note_text.strip(), "note_type": payload.note_type},
        ).mappings().one()
        db.execute(
            text("""
                INSERT INTO public.work_task_events
                    (task_id, actor_user_id, event_type, event_details, created_at)
                VALUES (:task_id, :actor_id, 'ADMIN_MESSAGE_ADDED',
                        CAST(:details AS jsonb), now())
            """),
            {"task_id": task_id, "actor_id": user.id, "details": __import__("json").dumps({"note_id": str(note["id"]), "note_type": payload.note_type})},
        )
        _notify_user(
            db, task["assigned_to_user_id"], task_id, "TASK_ADMIN_MESSAGE",
            "New message from the task reviewer", payload.note_text.strip(),
            f"task:{task_id}:admin-message:{note['id']}",
        )
        db.commit()
        return dict(note)
    except Exception:
        db.rollback()
        raise


@router.post("/{task_id}/admin-notes", status_code=status.HTTP_201_CREATED)
def add_admin_private_note(
    task_id: UUID,
    payload: AdminPrivateNoteCreate,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = _task_or_404(db, task_id)
    permissions = _permission_codes(db, user.id)
    _require_access(task, user.id, permissions)
    _ensure_task_writes_enabled(db)
    if "tasks.review" not in permissions:
        raise HTTPException(status_code=403, detail="Admin-only notes")
    if task["status"] in ("APPROVED", "CLOSED", "REJECTED"):
        raise HTTPException(status_code=409, detail="Task is already finalized")
    import json
    try:
        row = db.execute(
            text("""
            INSERT INTO public.work_task_events
                (task_id, actor_user_id, event_type, event_details, created_at)
            VALUES (:task_id, :actor_id, 'ADMIN_PRIVATE_NOTE',
                    CAST(:details AS jsonb), now())
            RETURNING id, created_at
            """),
            {
                "task_id": task_id,
                "actor_id": user.id,
                "details": json.dumps({"note_text": payload.note_text.strip(), "private": True}),
            },
        ).mappings().one()
        db.commit()
        return dict(row)
    except Exception:
        db.rollback()
        raise


@router.get("/{task_id}/attachments")
def list_task_attachments(
    task_id: UUID,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = _task_or_404(db, task_id)
    permissions = _permission_codes(db, user.id)
    _require_access(task, user.id, permissions)
    rows = db.execute(
        text("""
        SELECT ta.id, ta.document_asset_id,
               cd.original_filename, cd.mime_type, cd.file_size_bytes,
               cd.created_at, cd.retention_type, cd.uploaded_by_user_id,
               uploader.username AS uploaded_by_username,
               COALESCE(cd.index_in_search, TRUE) AS index_in_search,
               ta.attachment_category,
               ('/api/ingestion/files/' || ta.document_asset_id::text) AS open_path
        FROM public.task_attachments ta
        JOIN public.central_documents cd ON cd.id::text = ta.document_asset_id::text
        JOIN public.work_tasks t ON t.id = ta.task_id
        LEFT JOIN public.users uploader ON uploader.id = cd.uploaded_by_user_id
        WHERE ta.task_id::text = :task_id
        ORDER BY ta.created_at, ta.id
        """),
        {"task_id": str(task_id)},
    ).mappings().all()
    return {"items": [dict(row) for row in rows], "count": len(rows)}


@router.post("/{task_id}/reassign")
def reassign_task(
    task_id: UUID,
    payload: TaskReassign,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = _task_or_404(db, task_id)
    permissions = _permission_codes(db, user.id)
    _require_access(task, user.id, permissions)
    _ensure_task_writes_enabled(db)
    if "tasks.assign" not in permissions or "tasks.review" not in permissions:
        raise HTTPException(status_code=403, detail="Admin task permission required")
    if task["status"] in ("APPROVED", "CLOSED", "REJECTED"):
        raise HTTPException(status_code=409, detail="Finalized tasks cannot be reassigned")
    reason = payload.reason.strip()
    if not reason:
        raise HTTPException(status_code=422, detail="A reassignment reason is required")
    assignee = db.execute(
        text("SELECT id FROM public.users WHERE id = :uid AND is_active = TRUE"),
        {"uid": payload.assigned_to_user_id},
    ).scalar_one_or_none()
    if assignee is None:
        raise HTTPException(status_code=422, detail="New assignee does not exist or is inactive")
    old_assignee = task["assigned_to_user_id"]
    if str(old_assignee) == str(payload.assigned_to_user_id):
        raise HTTPException(status_code=409, detail="Task is already assigned to this user")
    try:
        updated = db.execute(
            text("""
                UPDATE public.work_tasks
                SET assigned_to_user_id = :new_assignee,
                    assigned_by_user_id = :actor_id,
                    updated_at = now(),
                    row_version = row_version + 1
                WHERE id = :task_id AND row_version = :row_version
                RETURNING id, task_number, status, assigned_to_user_id,
                          assigned_by_user_id, row_version, updated_at
            """),
            {
                "new_assignee": payload.assigned_to_user_id,
                "actor_id": user.id,
                "task_id": task_id,
                "row_version": task["row_version"],
            },
        ).mappings().first()
        if updated is None:
            raise HTTPException(status_code=409, detail="Task changed concurrently; reload and retry")
        import json
        db.execute(
            text("""
                INSERT INTO public.work_task_events
                    (task_id, actor_user_id, event_type, from_status, to_status, event_details, created_at)
                VALUES (:task_id, :actor_id, 'TASK_REASSIGNED', :status, :status,
                        CAST(:details AS jsonb), now())
            """),
            {
                "task_id": task_id,
                "actor_id": user.id,
                "status": task["status"],
                "details": json.dumps({
                    "from_user_id": str(old_assignee),
                    "to_user_id": str(payload.assigned_to_user_id),
                    "reason": reason,
                }),
            },
        )
        _notify_user(
            db, old_assignee, task_id, "TASK_REASSIGNED",
            "A task has been reassigned", f"Task #{task['task_number']} has been reassigned to another employee.",
            f"task:{task_id}:reassigned-from:{updated['row_version']}",
        )
        _notify_user(
            db, payload.assigned_to_user_id, task_id, "TASK_ASSIGNED",
            "A task has been assigned to you", task["title"],
            f"task:{task_id}:reassigned-to:{updated['row_version']}",
        )
        db.commit()
        return dict(updated)
    except Exception:
        db.rollback()
        raise


@router.post("/{task_id}/status")
def change_task_status(
    task_id: UUID,
    payload: StatusChange,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = _task_or_404(db, task_id)
    permissions = _permission_codes(db, user.id)
    _require_access(task, user.id, permissions)
    _ensure_task_writes_enabled(db)

    actor_id = str(user.id)
    assignee_id = str(task["assigned_to_user_id"])
    current = task["status"]
    action = payload.action

    # Enforce transitions and role separation on the server.
    is_admin = "tasks.review" in permissions
    transitions = {
        "acknowledge": ("ASSIGNED", "ACKNOWLEDGED", "tasks.update_own", True),
        "start": ("ACKNOWLEDGED", "IN_PROGRESS", "tasks.update_own", True),
        "block": ("IN_PROGRESS", "BLOCKED", "tasks.update_own", True),
        "submit": ("IN_PROGRESS", "SUBMITTED", "tasks.update_own", True),
        "resubmit": ("RETURNED", "IN_PROGRESS", "tasks.update_own", True),
        "resume": ("BLOCKED", "IN_PROGRESS", "tasks.update_own", True),
        "return": ("SUBMITTED", "RETURNED", "tasks.review", False),
        "reject": ("SUBMITTED", "REJECTED", "tasks.review", False),
        "approve": ("SUBMITTED", "APPROVED", "tasks.review", False),
        "close": ("APPROVED", "CLOSED", "tasks.close", False),
        # BLOCKED is reused for parked review work because the existing DB
        # status constraint does not include PARKED. The event records intent.
        "park": ("SUBMITTED", "BLOCKED", "tasks.review", False),
        "resume_review": ("BLOCKED", "SUBMITTED", "tasks.review", False),
    }
    if action not in transitions:
        raise HTTPException(status_code=422, detail="Unsupported action")
    expected_from, next_status, required_permission, assignee_only = transitions[action]
    if required_permission not in permissions:
        raise HTTPException(
            status_code=403, detail="Missing permission for this action"
        )
    if current != expected_from:
        raise HTTPException(
            status_code=409, detail=f"Cannot {action} a task in status {current}"
        )
    if assignee_only and actor_id != assignee_id:
        raise HTTPException(
            status_code=403, detail="Only the assigned employee may perform this action"
        )
    if action in ("park", "resume_review") and not is_admin:
        raise HTTPException(status_code=403, detail="Only an admin may park or resume review")
    if current == "BLOCKED":
        latest_event = db.execute(
            text("""
                SELECT event_type
                FROM public.work_task_events
                WHERE task_id = :task_id AND to_status IS NOT NULL
                ORDER BY created_at DESC, id DESC
                LIMIT 1
            """),
            {"task_id": task_id},
        ).scalar_one_or_none()
        is_review_parked = latest_event == "PARKED_FOR_LATER"
        if action == "resume_review" and not is_review_parked:
            raise HTTPException(status_code=409, detail="This task is blocked for employee work, not parked for review")
        if action == "start" and is_review_parked:
            raise HTTPException(status_code=409, detail="This task is parked for admin review; use Resume review")
    if action in ("return", "reject") and not (payload.reason and payload.reason.strip()):
        raise HTTPException(
            status_code=422, detail="A reason is required when returning or rejecting work"
        )
    if action == "submit" and not (payload.completion_remarks and payload.completion_remarks.strip()):
        raise HTTPException(
            status_code=422, detail="Completion remarks are required when submitting work"
        )
    if action != "submit" and payload.submission_attachment_ids:
        raise HTTPException(status_code=422, detail="Submission attachments are only accepted with submit action")
    if action == "submit":
        if task.get("requires_evidence") and not payload.submission_attachment_ids:
            raise HTTPException(status_code=422, detail="Supporting evidence is required for this task")
        if len(set(payload.submission_attachment_ids)) != len(payload.submission_attachment_ids):
            raise HTTPException(status_code=422, detail="Duplicate submission attachment IDs are not allowed")
        if payload.submission_attachment_ids:
            valid_ids = db.execute(
                text("""
                    SELECT ta.id
                    FROM public.task_attachments ta
                    JOIN public.central_documents cd
                      ON cd.id::text = ta.document_asset_id::text
                    WHERE ta.task_id = :task_id
                      AND ta.id = ANY(CAST(:attachment_ids AS uuid[]))
                      AND cd.uploaded_by_user_id = :actor_id
                """),
                {"task_id": task_id, "attachment_ids": payload.submission_attachment_ids, "actor_id": user.id},
            ).scalars().all()
            if len(valid_ids) != len(payload.submission_attachment_ids):
                raise HTTPException(status_code=422, detail="Every submitted attachment must already belong to this task")

    now = datetime.now(UTC)
    submitted_at = now if action in ("submit",) else task["submitted_at"]
    # A returned task is entering a fresh correction cycle; clear the previous review timestamp.
    reviewed_at = (
        None if action == "resubmit"
        else now if action in ("return", "approve", "reject")
        else task["reviewed_at"]
    )
    closed_at = now if action == "close" else task["closed_at"]

    try:
        updated = (
            db.execute(
                text("""
            UPDATE public.work_tasks
            SET status = :next_status,
                submitted_at = :submitted_at,
                reviewed_at = :reviewed_at,
                closed_at = :closed_at,
                updated_at = now(),
                row_version = row_version + 1
            WHERE id = :task_id AND status = :expected_status
            RETURNING id, task_number, receipt_id, title, instructions, priority, status,
                      assigned_to_user_id, assigned_by_user_id, created_by_user_id,
                      due_at, submitted_at, reviewed_at, closed_at, created_at,
                      updated_at, row_version
        """),
                {
                    "next_status": next_status,
                    "submitted_at": submitted_at,
                    "reviewed_at": reviewed_at,
                    "closed_at": closed_at,
                    "task_id": task_id,
                    "expected_status": expected_from,
                },
            )
            .mappings()
            .first()
        )
        if updated is None:
            raise HTTPException(
                status_code=409, detail="Task changed concurrently; reload and retry"
            )
        if action == "submit":
            submission = db.execute(
                text("""
                    INSERT INTO public.work_task_submissions
                        (task_id, submission_number, submitted_by_user_id, completion_remarks, created_at)
                    VALUES (
                        :task_id,
                        COALESCE((SELECT MAX(submission_number) + 1 FROM public.work_task_submissions WHERE task_id = :task_id), 1),
                        :actor_id, :remarks, now()
                    )
                    RETURNING id
                """),
                {"task_id": task_id, "actor_id": user.id, "remarks": payload.completion_remarks.strip()},
            ).scalar_one()
            db.execute(
                text("""
                    INSERT INTO public.work_task_submission_files (submission_id, task_attachment_id)
                    SELECT :submission_id, ta.id
                    FROM public.task_attachments ta
                    WHERE ta.task_id = :task_id AND ta.id = ANY(CAST(:attachment_ids AS uuid[]))
                """),
                {"submission_id": submission, "task_id": task_id, "attachment_ids": payload.submission_attachment_ids},
            )
            if payload.submission_attachment_ids:
                db.execute(
                    text("""
                        UPDATE public.task_attachments
                        SET attachment_category = 'FINAL_SUBMISSION'
                        WHERE task_id = :task_id AND id = ANY(CAST(:attachment_ids AS uuid[]))
                    """),
                    {"task_id": task_id, "attachment_ids": payload.submission_attachment_ids},
                )
            db.execute(
                text("""
                    INSERT INTO public.work_task_notes
                        (task_id, author_user_id, note_text, note_type, created_at)
                    VALUES (:task_id, :actor_id, :note_text, 'REVIEW', now())
                """),
                {
                    "task_id": task_id,
                    "actor_id": user.id,
                    "note_text": payload.completion_remarks.strip(),
                },
            )
        if action in ("return", "approve", "reject"):
            db.execute(
                text("""
                    UPDATE public.work_task_submissions
                    SET reviewed_by_user_id = :reviewer_id,
                        review_action = :review_action,
                        review_reason = :reason,
                        reviewed_at = now()
                    WHERE id = (
                        SELECT id FROM public.work_task_submissions
                        WHERE task_id = :task_id
                        ORDER BY submission_number DESC LIMIT 1
                    )
                """),
                {
                    "reviewer_id": user.id,
                    "review_action": {"return": "RETURNED", "approve": "APPROVED", "reject": "REJECTED"}[action],
                    "reason": payload.reason,
                    "task_id": task_id,
                },
            )
        db.execute(
            text("""
            INSERT INTO public.work_task_events
                (task_id, actor_user_id, event_type, from_status, to_status, event_details, created_at)
            VALUES (:task_id, :actor_id, :event_type, :from_status, :to_status,
                    CAST(:details AS jsonb), now())
        """),
            {
                "task_id": task_id,
                "actor_id": user.id,
                "event_type": {
                    "park": "PARKED_FOR_LATER",
                    "resume_review": "REVIEW_RESUMED",
                }.get(action, action.upper()),
                "from_status": current,
                "to_status": next_status,
                "details": __import__("json").dumps({
                    "reason": payload.reason,
                    "completion_remarks": payload.completion_remarks.strip() if payload.completion_remarks else None,
                }),
            },
        )
        if action == "submit":
            _notify_admins(db, task_id, "TASK_SUBMITTED", "Task submitted for review", task["title"], f"task:{task_id}:submitted:{task['row_version']}")
        elif action in ("return", "approve", "reject"):
            _notify_user(
                db, task["assigned_to_user_id"], task_id, f"TASK_{action.upper()}",
                {"return": "Your task was returned for correction", "approve": "Your task was approved", "reject": "Your task was rejected"}[action],
                payload.reason or task["title"], f"task:{task_id}:{action}:{task['row_version']}",
            )
        elif action in ("acknowledge", "start", "block", "resume", "resubmit"):
            _notify_admins(
                db, task_id, f"TASK_{action.upper()}",
                f"Task {action.replace('_', ' ')}",
                task["title"], f"task:{task_id}:{action}:{task['row_version']}",
            )
        elif action == "close":
            _notify_user(
                db, task["assigned_to_user_id"], task_id, "TASK_CLOSED",
                "Your task has been closed", task["title"],
                f"task:{task_id}:closed:{task['row_version']}",
            )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return dict(updated)

"""Drafts API — complete implementation for smartdms_rebuild schema.

Supports:
- Draft creation with reference to Dak receipt OR Office File
- Guided metadata: Section → Category → Subcategory
- Recipient management
- Priority selection
- File attachments via document_assets
- Approval workflow hooks
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import uuid4

from fastapi import (
    APIRouter,
    Depends,
    Form,
    HTTPException,
    Query,
)
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import get_db
from app.current_user import get_current_user
from app.database_safety import require_configured_database

router = APIRouter(prefix="/api/drafts", tags=["Drafts"])

MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024  # 2GB
CHUNK_SIZE = 10 * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".xls", ".csv", ".pptx", ".txt", ".md"}

DRAFT_STATUSES = {"WORKING", "DRAFT", "PENDING_APPROVAL", "APPROVED", "REJECTED", "DISPATCHED"}
DRAFT_FORMATS = {"LETTER", "MEMO", "NOTE", "ORDER", "REPORT"}
REFERENCE_TYPES = {"DAK_RECEIPT", "OFFICE_FILE", "NONE"}


def _guard_database(db: Session) -> None:
    require_configured_database(db, "draft operation")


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


def _next_draft_number(db: Session, year: int) -> str:
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:k))"),
        {"k": f"smartdms-draft:{year}"},
    )
    last = db.execute(
        text(r"""
        SELECT MAX(NULLIF(regexp_replace(draft_number, '^.*\/([0-9]+)$', '\1'), draft_number)::bigint)
        FROM public.drafts WHERE draft_number LIKE :pattern
    """),
        {"pattern": f"DRAFT/{year}/%"},
    ).scalar()
    return f"DRAFT/{year}/{int(last or 0) + 1:06d}"


def _draft_view(row) -> dict:
    return {
        "id": str(row["id"]),
        "draft_number": row["draft_number"],
        "draft_title": row["draft_title"],
        "subject": row.get("subject"),
        "reference_number": row.get("reference_number"),
        "reference_type": row.get("reference_type"),
        "draft_type": row.get("origin_type"),
        "linked_work_task_id": str(row["linked_work_task_id"]) if row.get("linked_work_task_id") else None,
        "draft_status": row["draft_status"],
        "draft_format": row.get("draft_format"),
        "enable_multi_sign": row.get("enable_multi_sign", False),
        "approval_required": row.get("approval_required", False),
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
        # Reference links
        "office_file_id": str(row["office_file_id"])
        if row.get("office_file_id")
        else None,
        "source_receipt_id": str(row["source_receipt_id"])
        if row.get("source_receipt_id")
        else None,
        "office_file_number": row.get("office_file_number"),
        "source_diary_number": row.get("source_diary_number"),
        "work_task_number": row.get("work_task_number"),
        # Master data names
        "section_name": row.get("section_name"),
        "category_name": row.get("category_name"),
        "subcategory_name": row.get("subcategory_name"),
        "priority_name": row.get("priority_name"),
        "communication_type_name": row.get("communication_type_name"),
        "language_name": row.get("language_name"),
        "draft_nature": row.get("draft_nature"),
        "recipient_type_name": row.get("recipient_type_name"),
        # IDs
        "section_id": str(row["section_id"]) if row.get("section_id") else None,
        "category_id": str(row["category_id"]) if row.get("category_id") else None,
        "subcategory_id": str(row["subcategory_id"])
        if row.get("subcategory_id")
        else None,
        "priority_id": str(row["priority_id"]) if row.get("priority_id") else None,
        "communication_type_id": str(row["communication_type_id"])
        if row.get("communication_type_id")
        else None,
        "language_id": str(row["language_id"]) if row.get("language_id") else None,
        "recipient_type_id": str(row["recipient_type_id"])
        if row.get("recipient_type_id")
        else None,
        "created_by_user_id": str(row["created_by_user_id"])
        if row.get("created_by_user_id")
        else None,
        "current_version_id": str(row["current_version_id"])
        if row.get("current_version_id")
        else None,
    }


# ==============================================================================
# MASTER LOOKUPS
# ==============================================================================


@router.get("/masters/{master_name}")
def draft_masters(
    master_name: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    section_id: str | None = None,
    limit: int = Query(300, ge=1, le=500),
):
    _guard_database(db)
    _require_permission(db, user, "drafts.read")

    if master_name == "organization-units":
        rows = (
            db.execute(
                text("""
            SELECT id::text AS id, unit_name AS name
            FROM public.organization_units
            WHERE unit_type='SECTION' AND is_active=true ORDER BY unit_name LIMIT :limit
        """),
                {"limit": limit},
            )
            .mappings()
            .all()
        )
        return {"items": [dict(r) for r in rows]}

    if master_name == "subject-categories":
        rows = (
            db.execute(
                text("""
            SELECT id::text AS id, category_name AS name, section_id::text AS section_id
            FROM public.subject_categories
            WHERE is_active=true AND (CAST(:sid AS text)='' OR section_id::text = :sid)
            ORDER BY category_name LIMIT :limit
        """),
                {"sid": section_id or "", "limit": limit},
            )
            .mappings()
            .all()
        )
        return {"items": [dict(r) for r in rows]}

    if master_name == "subcategories":
        rows = (
            db.execute(
                text("""
            SELECT id::text AS id, subcategory_name AS name
            FROM public.subject_subcategories
            WHERE is_active=true AND category_id::text = :cid
            ORDER BY subcategory_name LIMIT :limit
        """),
                {"cid": section_id or "", "limit": limit},
            )
            .mappings()
            .all()
        )
        return {"items": [dict(r) for r in rows]}

    # Generic master tables
    table_map = {
        "communication-types": ("communication_types", "type_name"),
        "languages": ("languages", "language_name"),
        "draft-natures": ("draft_natures", "nature_name"),
        "recipient-types": ("recipient_types", "type_name"),
        "reply-types": ("reply_types", "type_name"),
        "priority-levels": ("priority_levels", "priority_name"),
    }
    spec = table_map.get(master_name)
    if not spec:
        raise HTTPException(404, "Unknown draft master")
    table, label = spec
    rows = (
        db.execute(
            text(
                f'SELECT id::text AS id, "{label}" AS name FROM public."{table}" '
                f'WHERE is_active=true ORDER BY "{label}" LIMIT :limit'
            ),
            {"limit": limit},
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows]}


# ==============================================================================
# REFERENCE LOOKUPS (for "Draft for" selector)
# ==============================================================================


@router.get("/references/dak-receipts")
def list_dak_receipts_for_reference(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    q: str = "",
    office_file_id: str | None = None,
    limit: int = Query(50, ge=1, le=200),
):
    _guard_database(db)
    _require_permission(db, user, "drafts.read")
    pattern = f"%{q}%"
    rows = (
        db.execute(
            text("""
        SELECT id::text AS id, diary_number, subject, sender_name_snapshot,
               diary_received_date, office_file_id::text AS office_file_id
        FROM public.document_receipts
        WHERE (diary_number ILIKE :p OR subject ILIKE :p OR sender_name_snapshot ILIKE :p)
          AND (CAST(:fid AS TEXT) IS NULL OR office_file_id::text = CAST(:fid AS TEXT))
        ORDER BY created_at DESC LIMIT :limit
    """),
            {"p": pattern, "fid": office_file_id, "limit": limit},
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows]}


@router.get("/references/office-files")
def list_office_files_for_reference(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    q: str = "",
    section_id: str | None = None,
    limit: int = Query(50, ge=1, le=200),
):
    _guard_database(db)
    _require_permission(db, user, "drafts.read")
    pattern = f"%{q}%"
    rows = (
        db.execute(
            text("""
        SELECT f.id::text AS id, f.file_number, f.file_title, f.file_status,
               ou.unit_name AS section_name
        FROM public.office_files f
        LEFT JOIN public.organization_units ou ON ou.id::text = f.section_id::text
        WHERE (f.file_number ILIKE :p OR f.file_title ILIKE :p)
          AND (CAST(:sid AS TEXT) IS NULL OR f.section_id::text = CAST(:sid AS TEXT))
        ORDER BY f.file_number DESC LIMIT :limit
    """),
            {"p": pattern, "sid": section_id, "limit": limit},
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows]}


@router.get("/references/work-tasks/{office_file_id}")
def list_work_tasks_for_reference(
    office_file_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    q: str = "",
    limit: int = Query(100, ge=1, le=300),
):
    """Return tasks linked through their DAK receipt to the selected Office File.

    Deliberately does not filter by task approval/status: approved and unapproved
    tasks are both eligible, as specified for Outgoing Drafts.
    """
    _guard_database(db)
    _require_permission(db, user, "drafts.read")
    pattern = f"%{q}%"
    rows = db.execute(text("""
        SELECT wt.id::text AS id,
       wt.task_number,
       wt.title,
       wt.status,
       wt.office_file_id::text AS office_file_id
FROM public.work_tasks wt
WHERE wt.office_file_id::text = :fid
          AND (:q = '' OR wt.task_number ILIKE :pattern OR wt.title ILIKE :pattern)
        ORDER BY wt.created_at DESC
        LIMIT :limit
    """), {"fid": office_file_id, "q": q, "pattern": pattern, "limit": limit}).mappings().all()
    return {"items": [dict(r) for r in rows]}


# ==============================================================================
# LIST / DETAIL
# ==============================================================================


@router.get("")
def list_drafts(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    q: str | None = None,
    status_filter: str | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    _guard_database(db)
    _require_permission(db, user, "drafts.read")
    pattern = f"%{q or ''}%"
    rows = (
        db.execute(
            text("""
        SELECT d.*,
               f.file_number AS office_file_number,
               r.diary_number AS source_diary_number,
               wt.task_number AS work_task_number,
               ou.unit_name AS section_name,
               sc.category_name AS category_name,
               ss.subcategory_name AS subcategory_name,
               pl.priority_name AS priority_name,
               ct.type_name AS communication_type_name,
               lg.language_name AS language_name,
               rt.type_name AS recipient_type_name
        FROM public.drafts d
        LEFT JOIN public.office_files f ON f.id::text = d.office_file_id::text
        LEFT JOIN public.document_receipts r ON r.id::text = d.source_receipt_id::text
        LEFT JOIN public.work_tasks wt ON wt.id::text = d.linked_work_task_id::text
        LEFT JOIN public.organization_units ou ON ou.id::text = d.section_id::text
        LEFT JOIN public.subject_categories sc ON sc.id::text = d.category_id::text
        LEFT JOIN public.subject_subcategories ss ON ss.id::text = d.subcategory_id::text
        LEFT JOIN public.priority_levels pl ON pl.id::text = d.priority_id::text
        LEFT JOIN public.communication_types ct ON ct.id::text = d.communication_type_id::text
        LEFT JOIN public.languages lg ON lg.id::text = d.language_id::text
        LEFT JOIN public.recipient_types rt ON rt.id::text = d.recipient_type_id::text
        WHERE (CAST(:q AS text) = ''
               OR d.draft_number ILIKE :pattern
               OR d.draft_title ILIKE :pattern
               OR d.subject ILIKE :pattern)
          AND (CAST(:status_filter AS text) = '' OR d.draft_status = :status_filter)
        ORDER BY d.created_at DESC NULLS LAST
        LIMIT :limit OFFSET :offset
    """),
            {
                "q": q or "",
                "pattern": pattern,
                "status_filter": status_filter or "",
                "limit": limit,
                "offset": offset,
            },
        )
        .mappings()
        .all()
    )
    return {"items": [_draft_view(r) for r in rows], "count": len(rows)}


@router.get("/{draft_id}")
def get_draft(
    draft_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "drafts.read")
    row = (
        db.execute(
            text("""
        SELECT d.*,
               f.file_number AS office_file_number,
               r.diary_number AS source_diary_number,
               wt.task_number AS work_task_number,
               ou.unit_name AS section_name,
               sc.category_name AS category_name,
               ss.subcategory_name AS subcategory_name,
               pl.priority_name AS priority_name,
               ct.type_name AS communication_type_name,
               lg.language_name AS language_name,
               rt.type_name AS recipient_type_name
        FROM public.drafts d
        LEFT JOIN public.office_files f ON f.id::text = d.office_file_id::text
        LEFT JOIN public.document_receipts r ON r.id::text = d.source_receipt_id::text
        LEFT JOIN public.work_tasks wt ON wt.id::text = d.linked_work_task_id::text
        LEFT JOIN public.organization_units ou ON ou.id::text = d.section_id::text
        LEFT JOIN public.subject_categories sc ON sc.id::text = d.category_id::text
        LEFT JOIN public.subject_subcategories ss ON ss.id::text = d.subcategory_id::text
        LEFT JOIN public.priority_levels pl ON pl.id::text = d.priority_id::text
        LEFT JOIN public.communication_types ct ON ct.id::text = d.communication_type_id::text
        LEFT JOIN public.languages lg ON lg.id::text = d.language_id::text
        LEFT JOIN public.recipient_types rt ON rt.id::text = d.recipient_type_id::text
        WHERE d.id::text = :id
    """),
            {"id": draft_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise HTTPException(404, "Draft not found")

    data = _draft_view(row)

    # Load recipients
    recipients = (
        db.execute(
            text("""
        SELECT dr.id::text, dr.recipient_order, dr.recipient_name_snapshot,
               dr.designation_snapshot, dr.address_snapshot, dr.recipient_role,
               rt.type_name AS recipient_type_name
        FROM public.draft_recipients dr
        LEFT JOIN public.recipient_types rt ON rt.id::text = dr.recipient_type_id::text
        WHERE dr.draft_id::text = :did
        ORDER BY dr.recipient_order
    """),
            {"did": draft_id},
        )
        .mappings()
        .all()
    )
    data["recipients"] = [dict(r) for r in recipients]

    # Load versions
    versions = (
        db.execute(
            text("""
        SELECT id::text, version_number, version_status, created_at,
               created_by_user_id, change_summary, draft_content,
               content_html, content_plain_text, submitted_at, approved_at,
               is_immutable
        FROM public.draft_versions
        WHERE draft_id::text = :did
        ORDER BY version_number DESC
    """),
            {"did": draft_id},
        )
        .mappings()
        .all()
    )
    data["versions"] = [dict(v) for v in versions]

    return data


# ==============================================================================
# CREATE
# ==============================================================================


@router.post("", status_code=201)
def create_draft(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    draft_title: str = Form(..., max_length=500),
    draft_content: str = Form(...),
    draft_type: str = Form(...),
    draft_nature_id: str = Form(...),
    section_id: str = Form(...),
    office_file_id: str = Form(...),
    subject: str | None = Form(None, max_length=500),
    category_id: str | None = Form(None),
    subcategory_id: str | None = Form(None),
    priority_id: str | None = Form(None),
    source_receipt_id: str | None = Form(None),
    linked_work_task_id: str | None = Form(None),
    reference_number: str | None = Form(None, max_length=250),
    approval_required: bool = Form(False),
):
    """Create an Outgoing Draft using the approved DAK / File / Work Task flow."""
    _guard_database(db)
    _require_permission(db, user, "drafts.create")

    draft_type = draft_type.strip().upper()
    type_map = {
        "DAK_REPLY": "DAK_REPLY",
        "FILE_CORRESPONDENCE": "FILE_CORRESPONDENCE",
        "WORK_TASK": "WORK_TASK",
    }
    if draft_type not in type_map:
        raise HTTPException(422, "draft_type must be DAK_REPLY, FILE_CORRESPONDENCE or WORK_TASK")
    if not draft_title.strip() or not draft_content.strip():
        raise HTTPException(422, "Draft title and draft content are required")

    # Validate section and selected Office File relationship.
    section = db.execute(text("""
        SELECT id::text FROM public.organization_units
        WHERE id::text = :sid AND unit_type = 'SECTION' AND is_active = true
    """), {"sid": section_id}).scalar()
    if not section:
        raise HTTPException(422, "Select a valid active Section")

    office_file = db.execute(text("""
        SELECT id::text FROM public.office_files
        WHERE id::text = :fid AND section_id::text = :sid
    """), {"fid": office_file_id, "sid": section_id}).scalar()
    if not office_file:
        raise HTTPException(422, "Selected Office File does not belong to the selected Section")

    nature = db.execute(text("""
        SELECT nature_name FROM public.draft_natures
        WHERE id::text = :nid AND is_active = true
    """), {"nid": draft_nature_id}).scalar()
    if not nature:
        raise HTTPException(422, "Select a valid active Draft Nature")

    if category_id:
        valid_category = db.execute(text("""
            SELECT id FROM public.subject_categories
            WHERE id::text = :cid AND section_id::text = :sid AND is_active = true
        """), {"cid": category_id, "sid": section_id}).scalar()
        if not valid_category:
            raise HTTPException(422, "Category does not belong to the selected Section")
    if subcategory_id:
        valid_subcategory = db.execute(text("""
            SELECT id FROM public.subject_subcategories
            WHERE id::text = :scid AND category_id::text = :cid AND is_active = true
        """), {"scid": subcategory_id, "cid": category_id or ""}).scalar()
        if not valid_subcategory:
            raise HTTPException(422, "Subcategory does not belong to the selected Category")

    # Exactly one origin-specific source is accepted.
    if draft_type == "DAK_REPLY":
        if not source_receipt_id or linked_work_task_id:
            raise HTTPException(422, "DAK Reply requires a Registered DAK and no Work Task")
        valid_source = db.execute(text("""
            SELECT id FROM public.document_receipts
            WHERE id::text = :rid AND office_file_id::text = :fid
        """), {"rid": source_receipt_id, "fid": office_file_id}).scalar()
        if not valid_source:
            raise HTTPException(422, "Selected DAK does not belong to the selected Office File")
        reference_type = "DAK_RECEIPT"
    elif draft_type == "WORK_TASK":
        if not linked_work_task_id or source_receipt_id:
            raise HTTPException(422, "Work Task draft requires a Work Task and no DAK selector")
        valid_task = db.execute(text("""
            SELECT wt.id
            FROM public.work_tasks wt
            WHERE wt.id::text = :tid
              AND wt.office_file_id::text = :fid
        """), {
            "tid": linked_work_task_id,
            "fid": office_file_id,
        }).scalar()
        if not valid_task:
            raise HTTPException(422, "Selected Work Task does not belong to the selected Office File")
        reference_type = "OFFICE_FILE"
    else:
        if source_receipt_id or linked_work_task_id:
            raise HTTPException(422, "File Correspondence cannot include a DAK or Work Task selector")
        reference_type = "OFFICE_FILE"

    draft_id = str(uuid4())
    version_id = str(uuid4())
    now = datetime.now(UTC)
    draft_number = _next_draft_number(db, now.year)
    status = "PENDING_APPROVAL" if approval_required else "WORKING"
    try:
        db.execute(text("""
            INSERT INTO public.drafts (
                id, draft_number, office_file_id, source_receipt_id,
                draft_nature, draft_title, created_by_user_id, created_at,
                current_version_id, draft_status, enable_multi_sign, draft_format,
                category_id, updated_at, approval_required, section_id,
                subcategory_id, priority_id, subject, reference_number,
                reference_type, origin_type, linked_work_task_id
            ) VALUES (
                :id, :number, :file_id, :receipt_id,
                :nature, :title, :user_id, :now,
                :version_id, :status, false, 'LETTER',
                :category_id, :now, :approval, :section_id,
                :subcategory_id, :priority_id, :subject, :reference_number,
                :reference_type, :origin_type, :task_id
            )
        """), {
            "id": draft_id, "number": draft_number, "file_id": office_file_id,
            "receipt_id": source_receipt_id, "nature": nature,
            "title": draft_title.strip(), "user_id": str(user.id), "now": now,
            "version_id": version_id, "status": status,
            "category_id": category_id, "approval": approval_required,
            "section_id": section_id, "subcategory_id": subcategory_id,
            "priority_id": priority_id, "subject": subject,
            "reference_number": reference_number, "reference_type": reference_type,
            "origin_type": type_map[draft_type], "task_id": linked_work_task_id,
        })
        db.execute(text("""
            INSERT INTO public.draft_versions (
                id, draft_id, version_number, draft_content, content_plain_text,
                created_by_user_id, created_at, version_status, submitted_at,
                is_immutable
            ) VALUES (
                :id, :draft_id, 1, :content, :content,
                :user_id, :now, :status, :submitted_at, false
            )
        """), {
            "id": version_id, "draft_id": draft_id, "content": draft_content,
            "user_id": str(user.id), "now": now, "status": status,
            "submitted_at": now if approval_required else None,
        })

        if approval_required:
            db.execute(text("""
                INSERT INTO public.draft_approvals (
                    id,
                    draft_id,
                    draft_version_id,
                    approver_user_id,
                    approver_post_id,
                    approval_sequence,
                    approval_status,
                    assigned_at
                ) VALUES (
                    :id, :draft_id, :version_id,
                    NULL, NULL, 1, 'PENDING', :now
                )
            """), {
                "id": str(uuid4()),
                "draft_id": draft_id,
                "version_id": version_id,
                "now": now,
            })

        db.commit()
        return {"id": draft_id, "draft_number": draft_number, "draft_status": status,
                "current_version_id": version_id}
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, f"Draft rejected: {exc.orig}") from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(422, f"Draft could not be saved: {exc}") from exc


# ==============================================================================
# UPDATE STATUS
# ==============================================================================


@router.patch("/{draft_id}/status")
def update_draft_status(
    draft_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    new_status: str = Form(...),
):
    """Limited status update; approval/rejection must use review endpoints."""
    _guard_database(db)
    _require_permission(db, user, "drafts.update")
    if new_status not in {"WORKING", "DRAFT", "PENDING_APPROVAL"}:
        raise HTTPException(403, "APPROVED, REJECTED and DISPATCHED are controlled workflow states")
    row = db.execute(text("SELECT id FROM public.drafts WHERE id::text=:id"),
                     {"id": draft_id}).scalar()
    if not row:
        raise HTTPException(404, "Draft not found")
    db.execute(text("UPDATE public.drafts SET draft_status=:status, updated_at=:now WHERE id::text=:id"),
               {"status": new_status, "now": datetime.now(UTC), "id": draft_id})
    db.commit()
    return {"id": draft_id, "draft_status": new_status}


def _require_draft_admin(db: Session, user: Any) -> None:
    role = db.execute(text("SELECT lower(coalesce(role,'')) FROM public.users WHERE id=:uid"),
                      {"uid": user.id}).scalar() or ""
    if role not in {"admin", "system_admin", "super_admin"}:
        raise HTTPException(403, "Admin approval permission required")


@router.get("/admin/approval-queue")
def admin_approval_queue(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    q: str = "",
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    _guard_database(db)
    _require_draft_admin(db, user)
    pattern = f"%{q}%"
    rows = db.execute(text("""
        SELECT d.*, f.file_number AS office_file_number,
               r.diary_number AS source_diary_number,
               wt.task_number AS work_task_number,
               ou.unit_name AS section_name, pl.priority_name AS priority_name,
               sc.category_name AS category_name, ss.subcategory_name AS subcategory_name
        FROM public.drafts d
        LEFT JOIN public.office_files f ON f.id::text=d.office_file_id::text
        LEFT JOIN public.document_receipts r ON r.id::text=d.source_receipt_id::text
        LEFT JOIN public.work_tasks wt ON wt.id::text=d.linked_work_task_id::text
        LEFT JOIN public.organization_units ou ON ou.id::text=d.section_id::text
        LEFT JOIN public.priority_levels pl ON pl.id::text=d.priority_id::text
        LEFT JOIN public.subject_categories sc ON sc.id::text=d.category_id::text
        LEFT JOIN public.subject_subcategories ss ON ss.id::text=d.subcategory_id::text
        WHERE d.draft_status='PENDING_APPROVAL'
          AND (:q='' OR d.draft_number ILIKE :p OR d.draft_title ILIKE :p OR d.subject ILIKE :p)
        ORDER BY d.created_at ASC LIMIT :limit OFFSET :offset
    """), {"q": q, "p": pattern, "limit": limit, "offset": offset}).mappings().all()
    items = []
    for row in rows:
        item = _draft_view(row)
        version = db.execute(text("""
            SELECT id::text, version_number, draft_content, content_plain_text,
                   version_status, created_at
            FROM public.draft_versions
            WHERE id::text=:vid
        """), {"vid": row.get("current_version_id")}).mappings().first()
        item["current_version"] = dict(version) if version else None
        items.append(item)
    return {"items": items, "count": len(items)}


@router.patch("/{draft_id}/review/edit")
def admin_edit_draft(
    draft_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    draft_title: str = Form(..., max_length=500),
    draft_content: str = Form(...),
    subject: str | None = Form(None, max_length=500),
    change_summary: str | None = Form(None, max_length=1000),
):
    """Create a revised version and place it back in the Admin approval queue."""
    _guard_database(db)
    _require_draft_admin(db, user)
    if not draft_title.strip() or not draft_content.strip():
        raise HTTPException(422, "Draft title and content are required")
    try:
        draft = db.execute(text("""
            SELECT current_version_id::text, draft_status
            FROM public.drafts WHERE id::text=:id FOR UPDATE
        """), {"id": draft_id}).mappings().first()
        if not draft:
            raise HTTPException(404, "Draft not found")
        if draft["draft_status"] not in {"PENDING_APPROVAL", "REJECTED"}:
            raise HTTPException(409, "Only pending or rejected drafts can be revised")
        now = datetime.now(UTC)
        number = db.execute(text("""
            SELECT COALESCE(MAX(version_number), 0) + 1
            FROM public.draft_versions WHERE draft_id::text=:id
        """), {"id": draft_id}).scalar()
        old_version_id = draft["current_version_id"]
        if old_version_id:
            db.execute(text("""
                UPDATE public.draft_versions SET is_immutable=true
                WHERE id::text=:vid
            """), {"vid": old_version_id})
            db.execute(text("""
                UPDATE public.draft_approvals SET approval_status='SUPERSEDED'
                WHERE draft_id=:did AND draft_version_id=:vid
                  AND approval_status='PENDING'
            """), {"did": draft_id, "vid": old_version_id})
        version_id = str(uuid4())
        db.execute(text("""
            INSERT INTO public.draft_versions (
                id, draft_id, version_number, draft_content, content_plain_text,
                created_by_user_id, created_at, version_status, submitted_at,
                is_immutable, change_summary
            ) VALUES (
                :id, :did, :number, :content, :content, :uid, :now,
                'PENDING_APPROVAL', :now, false, :summary
            )
        """), {
            "id": version_id, "did": draft_id, "number": number,
            "content": draft_content, "uid": str(user.id), "now": now,
            "summary": change_summary or "Revised by Admin",
        })
        db.execute(text("""
            INSERT INTO public.draft_approvals (
                id, draft_id, draft_version_id, approver_user_id,
                approver_post_id, approval_sequence, approval_status, assigned_at
            ) VALUES (:id, :did, :vid, NULL, NULL, 1, 'PENDING', :now)
        """), {"id": str(uuid4()), "did": draft_id, "vid": version_id, "now": now})
        db.execute(text("""
            UPDATE public.drafts
            SET draft_title=:title, subject=:subject, current_version_id=:vid,
                draft_status='PENDING_APPROVAL', approval_required=true, updated_at=:now
            WHERE id::text=:id
        """), {
            "title": draft_title.strip(), "subject": subject,
            "vid": version_id, "now": now, "id": draft_id,
        })
        db.commit()
        return {"id": draft_id, "current_version_id": version_id,
                "version_number": number, "draft_status": "PENDING_APPROVAL"}
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


@router.post("/{draft_id}/review/approve")
def admin_approve_draft(
    draft_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_draft_admin(db, user)
    try:
        now = datetime.now(UTC)
        draft = db.execute(text("""
            SELECT current_version_id::text, draft_status
            FROM public.drafts WHERE id::text=:id FOR UPDATE
        """), {"id": draft_id}).mappings().first()
        if not draft:
            raise HTTPException(404, "Draft not found")
        if draft["draft_status"] != "PENDING_APPROVAL" or not draft["current_version_id"]:
            raise HTTPException(409, "Only a pending draft with a current version can be approved")
        result = db.execute(text("""
            UPDATE public.draft_approvals
            SET approval_status='APPROVED', approver_user_id=:uid, decided_at=:now
            WHERE draft_id=:did AND draft_version_id=:vid AND approval_status='PENDING'
        """), {"uid": str(user.id), "now": now, "did": draft_id,
              "vid": draft["current_version_id"]})
        if result.rowcount != 1:
            raise HTTPException(409, "Pending approval record not found for current version")
        db.execute(text("""
            UPDATE public.draft_versions
            SET version_status='APPROVED', approved_at=:now, is_immutable=true
            WHERE id::text=:vid
        """), {"now": now, "vid": draft["current_version_id"]})
        db.execute(text("""
            UPDATE public.drafts SET draft_status='APPROVED', updated_at=:now
            WHERE id::text=:id
        """), {"now": now, "id": draft_id})
        db.commit()
        return {"id": draft_id, "draft_status": "APPROVED",
                "approved_version_id": draft["current_version_id"]}
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


@router.post("/{draft_id}/review/reject")
def admin_reject_draft(
    draft_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    reason: str = Form(..., min_length=3, max_length=2000),
):
    _guard_database(db)
    _require_draft_admin(db, user)
    try:
        now = datetime.now(UTC)
        draft = db.execute(text("""
            SELECT current_version_id::text, draft_status
            FROM public.drafts WHERE id::text=:id FOR UPDATE
        """), {"id": draft_id}).mappings().first()
        if not draft:
            raise HTTPException(404, "Draft not found")
        if draft["draft_status"] != "PENDING_APPROVAL" or not draft["current_version_id"]:
            raise HTTPException(409, "Only a pending draft with a current version can be rejected")
        result = db.execute(text("""
            UPDATE public.draft_approvals
            SET approval_status='REJECTED', approver_user_id=:uid,
                decision_remarks=:reason, decided_at=:now
            WHERE draft_id=:did AND draft_version_id=:vid AND approval_status='PENDING'
        """), {"uid": str(user.id), "reason": reason, "now": now,
              "did": draft_id, "vid": draft["current_version_id"]})
        if result.rowcount != 1:
            raise HTTPException(409, "Pending approval record not found for current version")
        db.execute(text("""
            UPDATE public.draft_versions
            SET version_status='REJECTED', change_summary=:reason, is_immutable=true
            WHERE id::text=:vid
        """), {"reason": reason, "vid": draft["current_version_id"]})
        db.execute(text("""
            UPDATE public.drafts SET draft_status='REJECTED', updated_at=:now
            WHERE id::text=:id
        """), {"now": now, "id": draft_id})
        db.commit()
        return {"id": draft_id, "draft_status": "REJECTED", "reason": reason}
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


@router.post("/{draft_id}/resubmit")
def resubmit_rejected_draft(
    draft_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    draft_content: str = Form(...),
    change_summary: str | None = Form(None, max_length=1000),
):
    """Author resubmits a rejected draft as a new version."""
    _guard_database(db)
    _require_permission(db, user, "drafts.update")
    if not draft_content.strip():
        raise HTTPException(422, "Draft content is required")
    try:
        draft = db.execute(text("""
            SELECT created_by_user_id::text, current_version_id::text, draft_status
            FROM public.drafts WHERE id::text=:id FOR UPDATE
        """), {"id": draft_id}).mappings().first()
        if not draft:
            raise HTTPException(404, "Draft not found")
        if draft["created_by_user_id"] != str(user.id):
            raise HTTPException(403, "Only the draft creator can resubmit this draft")
        if draft["draft_status"] != "REJECTED":
            raise HTTPException(409, "Only rejected drafts can be resubmitted")
        now = datetime.now(UTC)
        number = db.execute(text("""
            SELECT COALESCE(MAX(version_number), 0) + 1
            FROM public.draft_versions WHERE draft_id::text=:id
        """), {"id": draft_id}).scalar()
        old_version_id = draft["current_version_id"]
        if old_version_id:
            db.execute(text("""
                UPDATE public.draft_versions SET is_immutable=true
                WHERE id::text=:vid
            """), {"vid": old_version_id})
        version_id = str(uuid4())
        db.execute(text("""
            INSERT INTO public.draft_versions (
                id, draft_id, version_number, draft_content, content_plain_text,
                created_by_user_id, created_at, version_status, submitted_at,
                is_immutable, change_summary
            ) VALUES (
                :id, :did, :number, :content, :content, :uid, :now,
                'PENDING_APPROVAL', :now, false, :summary
            )
        """), {
            "id": version_id, "did": draft_id, "number": number,
            "content": draft_content, "uid": str(user.id), "now": now,
            "summary": change_summary or "Resubmitted after rejection",
        })
        db.execute(text("""
            INSERT INTO public.draft_approvals (
                id, draft_id, draft_version_id, approver_user_id,
                approver_post_id, approval_sequence, approval_status, assigned_at
            ) VALUES (:id, :did, :vid, NULL, NULL, 1, 'PENDING', :now)
        """), {"id": str(uuid4()), "did": draft_id, "vid": version_id, "now": now})
        db.execute(text("""
            UPDATE public.drafts
            SET current_version_id=:vid, draft_status='PENDING_APPROVAL',
                approval_required=true, updated_at=:now
            WHERE id::text=:id
        """), {"vid": version_id, "now": now, "id": draft_id})
        db.commit()
        return {"id": draft_id, "current_version_id": version_id,
                "version_number": number, "draft_status": "PENDING_APPROVAL"}
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


# ==============================================================================
# RECIPIENTS
# ==============================================================================


@router.post("/{draft_id}/recipients", status_code=201)
def add_recipient(
    draft_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    recipient_name_snapshot: str = Form(..., max_length=200),
    recipient_role: str = Form("TO"),
    recipient_type_id: str | None = Form(None),
    contact_id: str | None = Form(None),
    organization_id: str | None = Form(None),
    designation_snapshot: str | None = Form(None, max_length=200),
    address_snapshot: str | None = Form(None),
    email_snapshot: str | None = Form(None, max_length=250),
    mobile_snapshot: str | None = Form(None, max_length=50),
):
    _guard_database(db)
    _require_permission(db, user, "drafts.update")

    # Get next order
    max_order = (
        db.execute(
            text("""
        SELECT COALESCE(MAX(recipient_order), 0) FROM public.draft_recipients WHERE draft_id::text = :did
    """),
            {"did": draft_id},
        ).scalar()
        or 0
    )

    recipient_id = str(uuid4())
    db.execute(
        text("""
        INSERT INTO public.draft_recipients (
            id, draft_id, recipient_order, recipient_type_id, contact_id, organization_id,
            recipient_name_snapshot, designation_snapshot, address_snapshot,
            email_snapshot, mobile_snapshot, recipient_role
        ) VALUES (
            :id, :draft_id, :order, :recipient_type_id, :contact_id, :organization_id,
            :name, :designation, :address, :email, :mobile, :role
        )
    """),
        {
            "id": recipient_id,
            "draft_id": draft_id,
            "order": max_order + 1,
            "recipient_type_id": recipient_type_id,
            "contact_id": contact_id,
            "organization_id": organization_id,
            "name": recipient_name_snapshot,
            "designation": designation_snapshot,
            "address": address_snapshot,
            "email": email_snapshot,
            "mobile": mobile_snapshot,
            "role": recipient_role,
        },
    )
    db.commit()
    return {"id": recipient_id, "recipient_order": max_order + 1}


@router.delete("/{draft_id}/recipients/{recipient_id}")
def remove_recipient(
    draft_id: str,
    recipient_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "drafts.update")
    db.execute(
        text("""
        DELETE FROM public.draft_recipients WHERE id::text = :rid AND draft_id::text = :did
    """),
        {"rid": recipient_id, "did": draft_id},
    )
    db.commit()
    return {"deleted": True}

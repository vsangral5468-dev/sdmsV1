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
import hashlib
import json
from typing import Annotated, Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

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

DRAFT_STATUSES = {"DRAFT", "PENDING_APPROVAL", "APPROVED", "REJECTED", "DISPATCHED"}
DRAFT_FORMATS = {"LETTER", "MEMO", "NOTE", "ORDER", "REPORT"}
REFERENCE_TYPES = {"DAK_RECEIPT", "OFFICE_FILE", "NONE"}


class DraftVersionCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    content: str = Field(min_length=1)
    change_summary: str | None = Field(default=None, max_length=500)


def _guard_database(db: Session) -> None:
    require_configured_database(db, "draft operation")


def _require_permission(db: Session, user: Any, permission: str) -> None:
    role = db.execute(
        text("SELECT role FROM public.users WHERE id=:uid"), {"uid": user.id}
    ).scalar()
    if str(role or "").strip().lower() in {"admin", "system_admin", "super_admin"}:
        return
    rbac_admin = db.execute(text("""
        SELECT 1 FROM public.user_roles ur
        JOIN public.app_roles r ON r.id=ur.role_id AND r.is_active=true
        WHERE ur.user_id::text=:uid
          AND upper(r.role_code) IN ('ADMIN', 'SYSTEM_ADMIN', 'SUPER_ADMIN')
        LIMIT 1
    """), {"uid": str(user.id)}).scalar()
    if rbac_admin:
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
        "origin_type": row.get("origin_type"),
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
    if not office_file_id:
        raise HTTPException(422, "Select an Office File before searching registered DAK.")
    pattern = f"%{q}%"
    rows = (
        db.execute(
            text("""
        SELECT id::text AS id, diary_number, subject, sender_name_snapshot,
               diary_received_date
        FROM public.document_receipts
        WHERE office_file_id::text = :fid
          AND (diary_number ILIKE :p OR subject ILIKE :p OR sender_name_snapshot ILIKE :p)
        ORDER BY created_at DESC LIMIT :limit
    """),
            {"p": pattern, "fid": office_file_id, "limit": limit},
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows]}




@router.get("/references/work-tasks")
def list_work_tasks_for_draft(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    office_file_id: str,
    q: str = "",
    limit: int = Query(100, ge=1, le=200),
):
    _guard_database(db)
    _require_permission(db, user, "drafts.read")
    rows = db.execute(text("""
        SELECT wt.id::text AS id, wt.task_number, wt.title, wt.status
        FROM public.work_tasks wt
        WHERE wt.office_file_id::text=:fid
          AND wt.status = 'APPROVED'
          AND (:q='' OR wt.task_number ILIKE :pattern OR wt.title ILIKE :pattern)
        ORDER BY wt.created_at DESC LIMIT :limit
    """), {"fid": office_file_id, "q": q, "pattern": f"%{q}%", "limit": limit}).mappings().all()
    return {"items": [dict(r) for r in rows]}


@router.get("/references/contacts")
def list_contacts_for_draft(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    q: str = "",
    identity_scope: str | None = None,
    limit: int = Query(100, ge=1, le=200),
):
    _guard_database(db)
    _require_permission(db, user, "drafts.read")
    rows = db.execute(text("""
        SELECT id::text AS id, contact_name, designation, organization_name,
               identity_scope, contact_type
        FROM public.contacts
        WHERE is_active=true
          AND (:scope IS NULL OR upper(identity_scope)=upper(:scope))
          AND (:q='' OR contact_name ILIKE :pattern OR designation ILIKE :pattern
               OR organization_name ILIKE :pattern OR workplace ILIKE :pattern)
        ORDER BY contact_name
        LIMIT :limit
    """), {"scope": identity_scope, "q": q, "pattern": f"%{q}%", "limit": limit}).mappings().all()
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
    if not section_id:
        raise HTTPException(422, "Select a Section before searching its Office Files.")
    pattern = f"%{q}%"
    rows = (
        db.execute(
            text("""
        SELECT f.id::text AS id, f.file_number, f.file_title, f.file_status,
               ou.unit_name AS section_name
        FROM public.office_files f
        LEFT JOIN public.organization_units ou ON ou.id::text = f.section_id::text
        WHERE f.section_id::text = :sid
          AND (:q = '' OR f.file_number ILIKE :p OR f.file_title ILIKE :p)
        ORDER BY f.opened_on DESC NULLS LAST, f.file_number
        LIMIT :limit
    """),
            {"q": q.strip(), "p": pattern, "sid": section_id, "limit": limit},
        )
        .mappings()
        .all()
    )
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
               ou.unit_name AS section_name,
               sc.category_name AS category_name,
               ss.subcategory_name AS subcategory_name,
               pl.priority_name AS priority_name,
               ct.type_name AS communication_type_name,
               lg.language_name AS language_name,
               rt.type_name AS recipient_type_name,
               wt.task_number AS linked_work_task_number,
               wt.title AS linked_work_task_title
        FROM public.drafts d
        LEFT JOIN public.office_files f ON f.id::text = d.office_file_id::text
        LEFT JOIN public.document_receipts r ON r.id::text = d.source_receipt_id::text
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
        LEFT JOIN public.organization_units ou ON ou.id::text = d.section_id::text
        LEFT JOIN public.subject_categories sc ON sc.id::text = d.category_id::text
        LEFT JOIN public.subject_subcategories ss ON ss.id::text = d.subcategory_id::text
        LEFT JOIN public.priority_levels pl ON pl.id::text = d.priority_id::text
        LEFT JOIN public.communication_types ct ON ct.id::text = d.communication_type_id::text
        LEFT JOIN public.languages lg ON lg.id::text = d.language_id::text
        LEFT JOIN public.recipient_types rt ON rt.id::text = d.recipient_type_id::text
        LEFT JOIN public.work_tasks wt ON wt.id::text=d.linked_work_task_id::text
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
    pertains = db.execute(text("""
        SELECT id::text, contact_id, identity_scope, contact_name_snapshot,
               designation_snapshot, organization_snapshot
        FROM public.draft_pertains_to WHERE draft_id=:did ORDER BY contact_name_snapshot
    """), {"did": draft_id}).mappings().all()
    data["pertains_to"] = [dict(r) for r in pertains]

    # Load versions
    versions = (
        db.execute(
            text("""
        SELECT dv.id::text, dv.version_number, dv.version_status, dv.created_at,
               dv.created_by_user_id, dv.change_summary, dv.draft_content, dv.content_plain_text,
               dv.is_immutable,
               COALESCE((
                   SELECT json_agg(json_build_object(
                       'id', dva.id::text,
                       'document_asset_id', da.id::text,
                       'original_filename', da.original_filename,
                       'mime_type', da.mime_type,
                       'size_bytes', da.size_bytes,
                       'description', dva.description,
                       'attachment_role', dva.attachment_role
                   ) ORDER BY dva.display_order, dva.uploaded_at)
                   FROM public.draft_version_attachments dva
                   JOIN public.document_assets da ON da.id::text=dva.document_asset_id::text
                   WHERE dva.draft_version_id::text=dv.id::text
               ), '[]'::json) AS attachments
        FROM public.draft_versions dv
        WHERE dv.draft_id::text = :did
        ORDER BY dv.version_number DESC
    """),
            {"did": draft_id},
        )
        .mappings()
        .all()
    )
    data["versions"] = [dict(v) for v in versions]

    approvals = db.execute(text("""
        SELECT da.id::text AS id, da.approval_sequence, da.approval_status,
               da.assigned_at, da.decided_at, da.decision_remarks,
               approver.display_name AS approver_name
        FROM public.draft_approvals da
        LEFT JOIN public.users approver ON approver.id::text=da.approver_user_id::text
        WHERE da.draft_id::text=:did
        ORDER BY da.approval_sequence DESC, da.assigned_at DESC
    """), {"did": draft_id}).mappings().all()
    data["approval_history"] = [dict(item) for item in approvals]

    return data


@router.post("/{draft_id}/versions", status_code=201)
def create_draft_version(
    draft_id: str,
    payload: DraftVersionCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "drafts.update")
    draft = db.execute(text("""
        SELECT id, draft_status, current_version_id, created_by_user_id
        FROM public.drafts WHERE id::text=:id FOR UPDATE
    """), {"id": draft_id}).mappings().first()
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found.")
    if draft["draft_status"] not in {"DRAFT", "WORKING", "REJECTED"}:
        raise HTTPException(status_code=409, detail="Only a working or returned draft can be revised.")
    if not payload.content.strip():
        raise HTTPException(status_code=422, detail="Draft content cannot be empty.")

    try:
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
                   {"key": f"smartdms-draft-version:{draft_id}"})
        version_number = db.execute(text("""
            SELECT COALESCE(MAX(version_number), 0) + 1
            FROM public.draft_versions WHERE draft_id::text=:did
        """), {"did": draft_id}).scalar()
        now = datetime.now(UTC)
        version_id = str(uuid4())
        digest = hashlib.sha256(payload.content.encode("utf-8")).hexdigest()
        version = db.execute(text("""
            INSERT INTO public.draft_versions
                (id, draft_id, version_number, version_status, draft_content,
                 content_plain_text, content_hash, content_hash_sha256,
                 created_by_user_id, created_at, change_summary, is_immutable)
            VALUES
                (:id, :did, :number, 'DRAFT', :content, :plain, :hash, :hash,
                 :uid, :at, :summary, false)
            RETURNING id::text AS id, version_number, version_status, created_at,
                      change_summary, content_hash_sha256
        """), {
            "id": version_id, "did": draft_id, "number": int(version_number or 1),
            "content": payload.content, "plain": payload.content, "hash": digest,
            "uid": str(user.id), "at": now,
            "summary": payload.change_summary or "Draft revised",
        }).mappings().one()
        db.execute(text("""
            UPDATE public.drafts
            SET current_version_id=:vid, draft_status='WORKING', updated_at=:at
            WHERE id::text=:did
        """), {"vid": version_id, "at": now, "did": draft_id})
        db.execute(text("""
            INSERT INTO public.workflow_events
                (target_type, target_id, event_type, event_at, after_data)
            VALUES ('draft', :did, 'DRAFT_VERSION_CREATED', :at, CAST(:after AS jsonb))
        """), {
            "did": draft_id, "at": now,
            "after": json.dumps({
                "version_id": version_id, "version_number": int(version_number or 1),
                "actor_user_id": str(user.id), "change_summary": payload.change_summary,
            }),
        })
        db.commit()
        return dict(version)
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail="Draft version could not be saved.") from exc


# ==============================================================================
# CREATE
# ==============================================================================


@router.post("", status_code=201)
def create_draft(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    draft_title: str = Form(..., max_length=500),
    subject: str | None = Form(None, max_length=500),
    draft_format: str = Form("LETTER"),
    section_id: str | None = Form(None),
    category_id: str | None = Form(None),
    subcategory_id: str | None = Form(None),
    priority_id: str | None = Form(None),
    communication_type_id: str = Form(...),
    language_id: str | None = Form(None),
    recipient_type_id: str | None = Form(None),
    reference_type: str = Form("OFFICE_FILE"),
    draft_nature: str = Form(..., max_length=50),
    origin_type: str = Form(..., max_length=40),
    linked_work_task_id: str | None = Form(None),
    content: str = Form(...),
    pertains_to_contact_ids: list[str] = Form([]),
    source_receipt_id: str | None = Form(None),
    office_file_id: str | None = Form(None),
    reference_number: str | None = Form(None, max_length=250),
    enable_multi_sign: bool = Form(False),
    approval_required: bool = Form(False),
):
    _guard_database(db)
    _require_permission(db, user, "drafts.create")

    if draft_format not in DRAFT_FORMATS:
        raise HTTPException(422, f"draft_format must be one of {DRAFT_FORMATS}")
    if reference_type not in REFERENCE_TYPES:
        raise HTTPException(422, f"reference_type must be one of {REFERENCE_TYPES}")
    if not office_file_id:
        raise HTTPException(422, "Select an Office File before creating a draft.")
    if origin_type not in {"DAK_REPLY", "TASK_CORRESPONDENCE", "FILE_CORRESPONDENCE", "OTHER_FILE_CORRESPONDENCE"}:
        raise HTTPException(422, "Select a valid Draft Origin / Nature of Correspondence.")
    if not content.strip():
        raise HTTPException(422, "Draft content is required.")

    file_row = db.execute(
        text("SELECT section_id FROM public.office_files WHERE id::text=:id"),
        {"id": office_file_id},
    ).mappings().first()
    if not file_row:
        raise HTTPException(422, "Selected Office File was not found.")
    if not section_id:
        raise HTTPException(422, "Select a Section before creating a draft.")
    if str(file_row["section_id"] or "") != str(section_id):
        raise HTTPException(422, "Selected Office File does not belong to the selected Section.")
    if category_id:
        category_matches = db.execute(text("""
            SELECT 1 FROM public.subject_categories
            WHERE id::text=:cid AND section_id::text=:sid AND is_active=true
        """), {"cid": category_id, "sid": section_id}).scalar()
        if not category_matches:
            raise HTTPException(422, "Selected Category does not belong to the selected Section.")
    if subcategory_id:
        subcategory_matches = db.execute(text("""
            SELECT 1 FROM public.subject_subcategories
            WHERE id::text=:scid AND category_id::text=:cid AND is_active=true
        """), {"scid": subcategory_id, "cid": category_id or ""}).scalar()
        if not subcategory_matches:
            raise HTTPException(422, "Selected Subcategory does not belong to the selected Category.")
    if origin_type == "DAK_REPLY":
        reference_type = "DAK_RECEIPT"
    else:
        reference_type = "OFFICE_FILE"

    # Validate reference consistency
    if reference_type == "DAK_RECEIPT" and not source_receipt_id:
        raise HTTPException(
            422, "source_receipt_id required when reference_type is DAK_RECEIPT"
        )
    if reference_type == "OFFICE_FILE" and not office_file_id:
        raise HTTPException(
            422, "office_file_id required when reference_type is OFFICE_FILE"
        )
    if linked_work_task_id:
        task_matches = db.execute(text("""
            SELECT 1 FROM public.work_tasks wt
            WHERE wt.id::text=:tid AND wt.office_file_id::text=:fid
              AND wt.status = 'APPROVED'
        """), {"tid": linked_work_task_id, "fid": office_file_id}).scalar()
        if not task_matches:
            raise HTTPException(422, "Selected Work Task does not belong to the selected Office File.")
    if origin_type == "TASK_CORRESPONDENCE" and not linked_work_task_id:
        raise HTTPException(422, "Select the Work Task for task-related correspondence.")
    if source_receipt_id:
        receipt_matches = db.execute(text("""
            SELECT 1 FROM public.document_receipts
            WHERE id::text=:rid AND office_file_id::text=:fid
        """), {"rid": source_receipt_id, "fid": office_file_id}).scalar()
        if not receipt_matches:
            raise HTTPException(422, "Selected registered DAK must belong to the selected Office File.")
    contacts = []
    if pertains_to_contact_ids:
        contacts = db.execute(text("""
            SELECT id::text AS id, contact_name, designation, organization_name, identity_scope
            FROM public.contacts WHERE is_active=true AND id::text = ANY(:ids)
        """), {"ids": pertains_to_contact_ids}).mappings().all()
        if len(contacts) != len(set(pertains_to_contact_ids)):
            raise HTTPException(422, "One or more selected Pertains To contacts are unavailable.")

    draft_id = str(uuid4())
    now = datetime.now(UTC)
    year = now.year
    draft_number = _next_draft_number(db, year)

    try:
        db.execute(
            text("""
            INSERT INTO public.drafts (
                id, draft_number, draft_title, subject, draft_format,
                section_id, category_id, subcategory_id, priority_id,
                communication_type_id, language_id, recipient_type_id,
                reference_type, source_receipt_id, office_file_id, reference_number,
                draft_nature, origin_type, linked_work_task_id,
                enable_multi_sign, approval_required,
                created_by_user_id, created_at, updated_at,
                draft_status
            ) VALUES (
                :id, :draft_number, :draft_title, :subject, :draft_format,
                :section_id, :category_id, :subcategory_id, :priority_id,
                :communication_type_id, :language_id, :recipient_type_id,
                :reference_type, :source_receipt_id, :office_file_id, :reference_number,
                :draft_nature, :origin_type, :linked_work_task_id,
                :enable_multi_sign, :approval_required,
                :created_by_user_id, :created_at, :updated_at,
                'DRAFT'
            )
        """),
            {
                "id": draft_id,
                "draft_number": draft_number,
                "draft_title": draft_title,
                "subject": subject,
                "draft_format": draft_format,
                "section_id": section_id,
                "category_id": category_id,
                "subcategory_id": subcategory_id,
                "priority_id": priority_id,
                "communication_type_id": communication_type_id,
                "language_id": language_id,
                "recipient_type_id": recipient_type_id,
                "reference_type": reference_type,
                "source_receipt_id": source_receipt_id,
                "office_file_id": office_file_id,
                "reference_number": reference_number,
                "draft_nature": draft_nature,
                "origin_type": origin_type,
                "linked_work_task_id": linked_work_task_id,
                "enable_multi_sign": enable_multi_sign,
                "approval_required": approval_required,
                "created_by_user_id": str(user.id),
                "created_at": now,
                "updated_at": now,
            },
        )

        # Create initial version
        version_id = str(uuid4())
        content_digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        db.execute(
            text("""
            INSERT INTO public.draft_versions (
                id, draft_id, version_number, version_status, draft_content,
                content_plain_text, content_hash, content_hash_sha256,
                created_by_user_id, created_at, is_immutable
            ) VALUES (
                :id, :draft_id, 1, 'DRAFT', :content,
                :content, :digest, :digest, :user_id, :now, false
            )
        """),
            {
                "id": version_id,
                "draft_id": draft_id,
                "user_id": str(user.id),
                "now": now,
                "content": content,
                "digest": content_digest,
            },
        )

        for contact in contacts:
            db.execute(text("""
                INSERT INTO public.draft_pertains_to
                (draft_id, contact_id, identity_scope, contact_name_snapshot,
                 designation_snapshot, organization_snapshot, created_by_user_id)
                VALUES (:did, :cid, :scope, :name, :designation, :organization, :uid)
            """), {
                "did": draft_id, "cid": contact["id"], "scope": contact["identity_scope"],
                "name": contact["contact_name"], "designation": contact["designation"],
                "organization": contact["organization_name"], "uid": str(user.id),
            })

        db.execute(
            text("UPDATE public.drafts SET current_version_id = :vid WHERE id = :id"),
            {"vid": version_id, "id": draft_id},
        )
        db.execute(text("""
            INSERT INTO public.workflow_events
                (target_type, target_id, event_type, event_at, after_data)
            VALUES ('draft', :did, 'DRAFT_CREATED', :at, CAST(:after AS jsonb))
        """), {
            "did": draft_id, "at": now,
            "after": json.dumps({
                "draft_number": draft_number, "version_id": version_id,
                "actor_user_id": str(user.id), "origin_type": origin_type,
            }),
        })

        db.commit()
        return {"id": draft_id, "draft_number": draft_number, "status": "DRAFT"}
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
    _guard_database(db)
    _require_permission(db, user, "drafts.update")
    if new_status not in {"DRAFT", "WORKING"}:
        raise HTTPException(403, "Approval, rejection and dispatch statuses can only be changed by their workflow actions.")

    row = (
        db.execute(
            text("SELECT id, draft_status FROM public.drafts WHERE id::text = :id"), {"id": draft_id}
        )
        .mappings()
        .first()
    )
    if not row:
        raise HTTPException(404, "Draft not found")
    if row["draft_status"] not in {"DRAFT", "WORKING"}:
        raise HTTPException(409, "This draft status is controlled by the approval and dispatch workflow.")

    db.execute(
        text("""
        UPDATE public.drafts SET draft_status = :s, updated_at = :now WHERE id::text = :id
    """),
        {"s": new_status, "now": datetime.now(UTC), "id": draft_id},
    )
    db.commit()
    return {"id": draft_id, "draft_status": new_status}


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

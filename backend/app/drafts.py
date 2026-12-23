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

DRAFT_STATUSES = {"DRAFT", "PENDING_APPROVAL", "APPROVED", "REJECTED", "DISPATCHED"}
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
        "draft_origin_type": row.get("draft_origin_type"),
        "work_task_id": str(row["work_task_id"]) if row.get("work_task_id") else None,
        "work_task_number": row.get("work_task_number"),
        "work_task_title": row.get("work_task_title"),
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
    pattern = f"%{q}%"
    rows = (
        db.execute(
            text("""
        SELECT id::text AS id, diary_number, subject, sender_name_snapshot,
               diary_received_date, office_file_id::text AS office_file_id
        FROM public.document_receipts
        WHERE (diary_number ILIKE :p OR subject ILIKE :p OR sender_name_snapshot ILIKE :p)
          AND (:file_id IS NULL OR office_file_id::text = :file_id)
        ORDER BY created_at DESC LIMIT :limit
    """),
            {"p": pattern, "file_id": office_file_id, "limit": limit},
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
          AND (:sid IS NULL OR f.section_id::text = :sid)
        ORDER BY f.created_at DESC LIMIT :limit
    """),
            {"p": pattern, "sid": section_id, "limit": limit},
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
               wt.task_number AS work_task_number, wt.title AS work_task_title,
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
        LEFT JOIN public.work_tasks wt ON wt.id::text = d.work_task_id::text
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
               wt.task_number AS work_task_number, wt.title AS work_task_title,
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
        LEFT JOIN public.work_tasks wt ON wt.id::text = d.work_task_id::text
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
               created_by_user_id, change_summary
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
    current_version = db.execute(text("""
        SELECT id::text, version_number, draft_content, content_plain_text
        FROM public.draft_versions
        WHERE id::text=:vid AND draft_id::text=:did
    """), {"vid": data.get("current_version_id") or "", "did": draft_id}).mappings().first()
    data["content"] = current_version["draft_content"] if current_version else ""
    pertains = db.execute(text("""
        SELECT id::text, contact_id::text, organization_unit_id::text,
               department_id::text, organization_post_id::text, identity_scope, name_snapshot,
               designation_snapshot, organization_snapshot
        FROM public.draft_pertains_to WHERE draft_id::text=:did ORDER BY created_at
    """), {"did": draft_id}).mappings().all()
    data["pertains_to"] = [dict(p) for p in pertains]
    return data


# ==============================================================================
# CREATE
# ==============================================================================


@router.post("", status_code=201)
def create_draft(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    draft_title: str = Form(..., max_length=500),
    draft_nature: str = Form(..., max_length=80),
    subject: str | None = Form(None, max_length=500),
    draft_format: str = Form("LETTER"),
    section_id: str | None = Form(None),
    category_id: str | None = Form(None),
    subcategory_id: str | None = Form(None),
    priority_id: str | None = Form(None),
    communication_type_id: str | None = Form(None),
    language_id: str | None = Form(None),
    recipient_type_id: str | None = Form(None),
    reference_type: str = Form("NONE"),
    source_receipt_id: str | None = Form(None),
    office_file_id: str | None = Form(None),
    reference_number: str | None = Form(None, max_length=250),
    enable_multi_sign: bool = Form(False),
    approval_required: bool = Form(False),
    draft_origin_type: str = Form(...),
    work_task_id: str | None = Form(None),
    content: str = Form(...),
    pertains_to_ids: list[str] = Form([]),
):
    _guard_database(db)
    _require_permission(db, user, "drafts.create")

    if draft_format not in DRAFT_FORMATS:
        raise HTTPException(422, f"draft_format must be one of {DRAFT_FORMATS}")
    if reference_type not in REFERENCE_TYPES:
        raise HTTPException(422, f"reference_type must be one of {REFERENCE_TYPES}")

    if not section_id or not office_file_id:
        raise HTTPException(422, "Select Section and Office File first.")
    valid_file = db.execute(text("""
        SELECT 1 FROM public.office_files
        WHERE id::text=:file_id AND section_id::text=:section_id
    """), {"file_id": office_file_id, "section_id": section_id}).scalar()
    if not valid_file:
        raise HTTPException(422, "The selected Office File does not belong to the selected Section.")
    if not draft_nature.strip():
        raise HTTPException(422, "Draft Nature is required.")
    if not content.strip():
        raise HTTPException(422, "Draft Content is required.")
    if draft_origin_type not in {"DAK_REPLY", "NEW_CORRESPONDENCE", "TASK_RELATED"}:
        raise HTTPException(422, "Invalid Drafting Type.")
    if draft_origin_type == "DAK_REPLY":
        valid_receipt = db.execute(text("SELECT 1 FROM public.document_receipts WHERE id::text=:rid AND office_file_id::text=:fid"), {"rid": source_receipt_id or "", "fid": office_file_id}).scalar()
        if not source_receipt_id or not valid_receipt:
            raise HTTPException(422, "Select a registered DAK belonging to this Office File.")
    if draft_origin_type == "TASK_RELATED":
        valid_task = db.execute(text("SELECT 1 FROM public.work_tasks WHERE id::text=:tid AND office_file_id::text=:fid"), {"tid": work_task_id or "", "fid": office_file_id}).scalar()
        if not valid_task:
            raise HTTPException(422, "Select a Work Task belonging to this Office File.")
    if draft_origin_type != "DAK_REPLY":
        source_receipt_id = None
    if draft_origin_type != "NEW_CORRESPONDENCE":
        reference_number = None
    # Validate reference consistency
    if reference_type == "DAK_RECEIPT" and not source_receipt_id:
        raise HTTPException(
            422, "source_receipt_id required when reference_type is DAK_RECEIPT"
        )
    if reference_type == "OFFICE_FILE" and not office_file_id:
        raise HTTPException(
            422, "office_file_id required when reference_type is OFFICE_FILE"
        )

    draft_id = str(uuid4())
    now = datetime.now(UTC)
    year = now.year
    draft_number = _next_draft_number(db, year)

    try:
        db.execute(
            text("""
            INSERT INTO public.drafts (
                id, draft_number, draft_title, draft_nature, subject, draft_format,
                section_id, category_id, subcategory_id, priority_id,
                communication_type_id, language_id, recipient_type_id,
                reference_type, source_receipt_id, office_file_id, reference_number,
                enable_multi_sign, approval_required, draft_origin_type, work_task_id,
                created_by_user_id, created_at, updated_at,
                draft_status
            ) VALUES (
                :id, :draft_number, :draft_title, :draft_nature, :subject, :draft_format,
                :section_id, :category_id, :subcategory_id, :priority_id,
                :communication_type_id, :language_id, :recipient_type_id,
                :reference_type, :source_receipt_id, :office_file_id, :reference_number,
                :enable_multi_sign, :approval_required, :draft_origin_type, :work_task_id,
                :created_by_user_id, :created_at, :updated_at,
                'DRAFT'
            )
        """),
            {
                "id": draft_id,
                "draft_number": draft_number,
                "draft_title": draft_title,
                "draft_nature": draft_nature,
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
                "enable_multi_sign": enable_multi_sign,
                "approval_required": approval_required,
                "draft_origin_type": draft_origin_type,
                "work_task_id": work_task_id if draft_origin_type == "TASK_RELATED" else None,
                "created_by_user_id": str(user.id),
                "created_at": now,
                "updated_at": now,
            },
        )

        # Create initial version
        version_id = str(uuid4())
        db.execute(
            text("""
            INSERT INTO public.draft_versions (
                id, draft_id, version_number, draft_content, content_plain_text, version_status,
                created_by_user_id, created_at, is_immutable
            ) VALUES (
                :id, :draft_id, 1, :content, :content, 'DRAFT',
                :user_id, :now, false
            )
        """),
            {
                "id": version_id,
                "draft_id": draft_id,
                "user_id": str(user.id),
                "now": now,
                "content": content,
            },
        )

        for identity_value in dict.fromkeys(pertains_to_ids):
            try:
                identity_type, identity_id = identity_value.split(":", 1)
            except ValueError:
                identity_type, identity_id = "CONTACT", identity_value
            if identity_type == "CONTACT":
                person = db.execute(text("""
                    SELECT id::text AS id, contact_name AS name, designation,
                           COALESCE(organization, organization_name) AS organization,
                           COALESCE(identity_scope, 'EXTERNAL') AS identity_scope
                    FROM public.contacts WHERE id::text=:id AND is_active=true
                """), {"id": identity_id}).mappings().first()
                if not person:
                    raise HTTPException(422, "A selected Pertains To contact is unavailable.")
                db.execute(text("""
                    INSERT INTO public.draft_pertains_to
                    (draft_id, contact_id, identity_scope, name_snapshot, designation_snapshot, organization_snapshot)
                    VALUES (:did, :identity_id, :scope, :name, :designation, :organization)
                """), {"did": draft_id, "identity_id": person["id"], "scope": person["identity_scope"],
                       "name": person["name"], "designation": person["designation"], "organization": person["organization"]})
            elif identity_type == "DEPARTMENT":
                office = db.execute(text("""
                    SELECT id::text AS id, name FROM public.departments
                    WHERE id::text=:id AND is_active=true
                """), {"id": identity_id}).mappings().first()
                if not office:
                    raise HTTPException(422, "A selected office is unavailable.")
                db.execute(text("""
                    INSERT INTO public.draft_pertains_to
                    (draft_id, department_id, identity_scope, name_snapshot, organization_snapshot)
                    VALUES (:did, :identity_id, 'INTERNAL', :name, :name)
                """), {"did": draft_id, "identity_id": office["id"], "name": office["name"]})
            elif identity_type == "POST":
                post = db.execute(text("""
                    SELECT op.id::text AS id, op.post_name AS name,
                           dg.name AS designation, d.name AS organization
                    FROM public.organization_posts op
                    LEFT JOIN public.designations dg ON dg.id=op.designation_id
                    LEFT JOIN public.departments d ON d.id=op.department_id
                    WHERE op.id::text=:id AND COALESCE(op.is_active, true)=true
                """), {"id": identity_id}).mappings().first()
                if not post:
                    raise HTTPException(422, "A selected office post is unavailable.")
                db.execute(text("""
                    INSERT INTO public.draft_pertains_to
                    (draft_id, organization_post_id, identity_scope, name_snapshot, designation_snapshot, organization_snapshot)
                    VALUES (:did, :identity_id, 'INTERNAL', :name, :designation, :organization)
                """), {"did": draft_id, "identity_id": post["id"], "name": post["name"],
                       "designation": post["designation"], "organization": post["organization"]})
            else:
                raise HTTPException(422, "Invalid Pertains To selection.")

        db.execute(
            text("UPDATE public.drafts SET current_version_id = :vid WHERE id = :id"),
            {"vid": version_id, "id": draft_id},
        )

        if approval_required:
            db.execute(text("""
                INSERT INTO public.draft_approvals
                (draft_id, draft_version_id, approver_user_id, approver_post_id,
                 approval_sequence, approval_status, assigned_at)
                VALUES (:draft_id, :version_id, NULL, NULL, 1, 'PENDING', :now)
            """), {"draft_id": draft_id, "version_id": version_id, "now": now})
            db.execute(text("""
                UPDATE public.drafts SET draft_status='PENDING_APPROVAL'
                WHERE id=:draft_id
            """), {"draft_id": draft_id})

        db.commit()
        return {"id": draft_id, "draft_number": draft_number,
                "status": "PENDING_APPROVAL" if approval_required else "DRAFT"}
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
    if new_status not in DRAFT_STATUSES:
        raise HTTPException(422, f"Invalid status. Must be one of {DRAFT_STATUSES}")

    row = (
        db.execute(
            text("SELECT id FROM public.drafts WHERE id::text = :id"), {"id": draft_id}
        )
        .mappings()
        .first()
    )
    if not row:
        raise HTTPException(404, "Draft not found")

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


@router.get("/references/contacts")
def list_draft_contacts(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    q: str = "",
    limit: int = Query(200, ge=1, le=500),
):
    _guard_database(db)
    _require_permission(db, user, "drafts.read")
    rows = db.execute(text("""
        SELECT 'CONTACT:' || c.id::text AS id, c.contact_name AS name, c.designation,
               COALESCE(c.organization, c.organization_name) AS organization,
               COALESCE(c.identity_scope, 'EXTERNAL') AS identity_scope,
               'CONTACT' AS identity_type
        FROM public.contacts c
        WHERE c.is_active=true
          AND (:q='' OR c.contact_name ILIKE :p OR COALESCE(c.organization, c.organization_name, '') ILIKE :p)
        UNION ALL
        SELECT 'DEPARTMENT:' || d.id::text AS id, d.name AS name,
               NULL::text AS designation, NULL::text AS organization,
               'INTERNAL' AS identity_scope, 'OFFICE' AS identity_type
        FROM public.departments d
        WHERE d.is_active=true AND (:q='' OR d.name ILIKE :p)
        UNION ALL
        SELECT 'POST:' || op.id::text AS id, op.post_name AS name,
               dg.name AS designation, d.name AS organization,
               'INTERNAL' AS identity_scope, 'POST' AS identity_type
        FROM public.organization_posts op
        LEFT JOIN public.designations dg ON dg.id=op.designation_id
        LEFT JOIN public.departments d ON d.id=op.department_id
        WHERE op.is_active=true
          AND (:q='' OR op.post_name ILIKE :p OR COALESCE(d.name,'') ILIKE :p)
        ORDER BY name LIMIT :limit
    """), {"q": q, "p": f"%{q}%", "limit": limit}).mappings().all()
    return {"items": [dict(r) for r in rows]}


@router.get("/references/work-tasks")
def list_draft_work_tasks(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    office_file_id: str,
    limit: int = Query(300, ge=1, le=500),
):
    _guard_database(db)
    _require_permission(db, user, "drafts.read")
    rows = db.execute(text("""
        SELECT id::text AS id, task_number, title, status, office_file_id::text AS office_file_id
        FROM public.work_tasks
        WHERE office_file_id::text=:file_id
        ORDER BY created_at DESC LIMIT :limit
    """), {"file_id": office_file_id, "limit": limit}).mappings().all()
    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.patch("/{draft_id}/admin-edit")
def admin_edit_pending_draft(
    draft_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    content: str = Form(...),
    draft_title: str | None = Form(None, max_length=500),
    subject: str | None = Form(None, max_length=500),
    priority_id: str | None = Form(None),
    change_summary: str = Form("Admin revision"),
):
    _guard_database(db)
    _require_permission(db, user, "drafts.approve")
    legacy_role = db.execute(text("SELECT LOWER(role) FROM public.users WHERE id=:uid AND is_active=true"), {"uid": user.id}).scalar()
    is_admin = str(legacy_role or "").strip() in {"admin", "system_admin", "super_admin"}
    if not is_admin:
        is_admin = bool(db.execute(text("""
            SELECT EXISTS (
                SELECT 1 FROM public.user_roles ur
                JOIN public.app_roles r ON r.id=ur.role_id AND r.is_active=true
                JOIN public.users u ON u.id=ur.user_id AND u.is_active=true
                WHERE ur.user_id=:uid AND LOWER(r.role_code) IN ('admin','system_admin','super_admin')
            )
        """), {"uid": user.id}).scalar())
    if not is_admin:
        raise HTTPException(403, "Only Admin may revise a pending draft.")
    if not content.strip():
        raise HTTPException(422, "Draft content cannot be empty.")
    draft = db.execute(text("""
        SELECT id, current_version_id, draft_status, draft_title
        FROM public.drafts WHERE id::text=:id FOR UPDATE
    """), {"id": draft_id}).mappings().first()
    if not draft:
        raise HTTPException(404, "Draft not found.")
    if draft["draft_status"] != "PENDING_APPROVAL":
        raise HTTPException(409, "Only a draft awaiting Admin approval can be edited.")
    if draft_title is not None and not draft_title.strip():
        raise HTTPException(422, "Draft Title cannot be empty.")
    latest_version = db.execute(text("""
        SELECT COALESCE(MAX(version_number), 0)
        FROM public.draft_versions WHERE draft_id::text=:did
    """), {"did": draft_id}).scalar() or 0
    new_version_id = str(uuid4())
    now = datetime.now(UTC)
    db.execute(text("""
        INSERT INTO public.draft_versions
        (id, draft_id, version_number, draft_content, content_plain_text,
         version_status, created_by_user_id, created_at, is_immutable, change_summary)
        VALUES (:id, :did, :number, :content, :content, 'DRAFT',
                :uid, :now, false, :summary)
    """), {"id": new_version_id, "did": draft_id, "number": int(latest_version) + 1,
           "content": content, "uid": str(user.id), "now": now, "summary": change_summary})
    db.execute(text("""
        UPDATE public.draft_versions SET is_immutable=true
        WHERE draft_id::text=:did AND id::text<>:new_id
    """), {"did": draft_id, "new_id": new_version_id})
    db.execute(text("""
        UPDATE public.drafts
        SET current_version_id=:vid, draft_title=COALESCE(:title, draft_title),
            subject=:subject, priority_id=:priority, updated_at=:now
        WHERE id::text=:did
    """), {"vid": new_version_id, "title": draft_title.strip() if draft_title is not None else None,
           "subject": subject, "priority": priority_id or None, "now": now, "did": draft_id})
    db.execute(text("""
        UPDATE public.draft_approvals SET draft_version_id=:vid
        WHERE draft_id::text=:did AND approval_status='PENDING'
    """), {"vid": new_version_id, "did": draft_id})
    db.commit()
    return {"id": draft_id, "status": "PENDING_APPROVAL", "updated": True}


@router.patch("/{draft_id}")
def edit_own_draft(
    draft_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    draft_title: str = Form(..., max_length=500),
    subject: str | None = Form(None, max_length=500),
    priority_id: str | None = Form(None),
    content: str = Form(...),
):
    """Owner/Admin may revise a non-approved draft; every edit creates a version."""
    _guard_database(db)
    _require_permission(db, user, "drafts.create")
    if not draft_title.strip() or not content.strip():
        raise HTTPException(422, "Draft Title and Draft Content are required.")
    draft = db.execute(text("""
        SELECT id, created_by_user_id, current_version_id, draft_status
        FROM public.drafts WHERE id::text=:id FOR UPDATE
    """), {"id": draft_id}).mappings().first()
    if not draft:
        raise HTTPException(404, "Draft not found.")
    legacy_role = db.execute(text("SELECT LOWER(role) FROM public.users WHERE id=:uid AND is_active=true"), {"uid": user.id}).scalar()
    is_admin = str(legacy_role or "").strip() in {"admin", "system_admin", "super_admin"}
    if not is_admin:
        is_admin = bool(db.execute(text("""
            SELECT EXISTS (
                SELECT 1 FROM public.user_roles ur
                JOIN public.app_roles r ON r.id=ur.role_id AND r.is_active=true
                JOIN public.users u ON u.id=ur.user_id AND u.is_active=true
                WHERE ur.user_id=:uid AND LOWER(r.role_code) IN ('admin','system_admin','super_admin')
            )
        """), {"uid": user.id}).scalar())
    if str(draft["created_by_user_id"]) != str(user.id) and not is_admin:
        raise HTTPException(403, "Only the draft creator or Admin may edit this draft.")
    if draft["draft_status"] not in {"DRAFT", "WORKING", "REJECTED"}:
        raise HTTPException(409, "Only Draft, Working or Rejected drafts can be edited.")
    latest = db.execute(text("""
        SELECT COALESCE(MAX(version_number), 0)
        FROM public.draft_versions WHERE draft_id::text=:did
    """), {"did": draft_id}).scalar() or 0
    new_version_id = str(uuid4())
    now = datetime.now(UTC)
    db.execute(text("""
        INSERT INTO public.draft_versions
        (id, draft_id, version_number, draft_content, content_plain_text,
         version_status, created_by_user_id, created_at, is_immutable, change_summary)
        VALUES (:id, :did, :number, :content, :content, 'DRAFT',
                :uid, :now, false, 'Draft revised by creator/Admin')
    """), {"id": new_version_id, "did": draft_id, "number": int(latest) + 1,
           "content": content, "uid": str(user.id), "now": now})
    db.execute(text("""
        UPDATE public.draft_versions SET is_immutable=true
        WHERE draft_id::text=:did AND id::text<>:new_id
    """), {"did": draft_id, "new_id": new_version_id})
    db.execute(text("""
        UPDATE public.drafts
        SET draft_title=:title, subject=:subject, priority_id=:priority,
            current_version_id=:vid, draft_status='DRAFT', updated_at=:now
        WHERE id::text=:did
    """), {"title": draft_title.strip(), "subject": subject, "priority": priority_id or None,
           "vid": new_version_id, "now": now, "did": draft_id})
    db.commit()
    return {"id": draft_id, "status": "DRAFT", "version_created": int(latest) + 1}

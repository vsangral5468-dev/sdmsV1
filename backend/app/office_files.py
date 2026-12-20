"""Office File register â€” ONE creation system for SFS and Non-SFS.

The address of a file = Section + Main Subject Category + Sub Category.
The system stores the first 3 letters of each name behind the file number.

    prefix  = SEC3-CAT3-SUB3
    SFS     -> prefix + "-" + user-entered base        e.g. EST-REC-TRA-005
    Non-SFS -> prefix + "-" + year + "-" + 5-digit seq  e.g. EST-REC-TRA-2026-00001

Pertains To = a Contact (identity only, never a login). Organization and Rank
are read from the Organizations / Ranks masters and frozen as snapshots.

/suggest is the single strictly-scoped endpoint used by Dak Register,
Drafts, Tasks and Direct Upload.
"""

import json
import re
from datetime import UTC, date, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import get_db
from app.current_user import get_current_user

router = APIRouter(prefix="/api/office-files", tags=["Office Files"])
EXPECTED_DATABASE = "smartdms_rebuild"
BASE_NUMBER_PATTERN = re.compile(r"^[A-Za-z0-9_.\-/]+$")
FILE_TYPES = {"SFS", "Non-SFS"}

FILE_MASTER_TABLES = {
    "retention-categories": ("retention_categories", "category_name"),
    "security-classifications": ("security_classifications", "classification_name"),
    "languages": ("languages", "language_name"),
}

_LIST_WHERE = """
WHERE (CAST(:q AS text) = '' OR f.file_number ILIKE :pattern OR f.file_title ILIKE :pattern)
  AND (CAST(:status AS text) = '' OR f.file_status = :status)
  AND (CAST(:section_id AS text) = '' OR f.section_id::text = :section_id)
  AND (CAST(:category_id AS text) = '' OR f.subject_category_id::text = :category_id)
  AND (CAST(:subcategory_id AS text) = '' OR f.subcategory_id::text = :subcategory_id)
"""


class OfficeFileCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    file_type: str = Field(default="SFS", max_length=20)
    file_nature: str = Field(default="Physical", max_length=20)
    pertains_to_contact_id: str | None = None
    pertains_to_type: str | None = Field(default=None, max_length=20)
    pertains_to_unit_id: str | None = None
    section_id: str = Field(min_length=1)
    subject_category_id: str = Field(min_length=1)
    subcategory_id: str = Field(min_length=1)
    file_number: str | None = Field(default=None, max_length=60)  # SFS base only
    file_year: int | None = None
    file_title: str = Field(min_length=1, max_length=500)
    computer_number: str | None = Field(default=None, max_length=100)
    opened_on: date
    retention_category_id: str | None = None
    security_classification_id: str | None = None
    language_id: str | None = None
    previous_reference: str | None = Field(default=None, max_length=100)
    later_reference: str | None = Field(default=None, max_length=100)
    file_remarks: str | None = None
    # legacy optional metadata â€” accepted, no longer used for numbering
    department_code: str | None = Field(default=None, max_length=50)
    basic_head_id: str | None = None
    secondary_head_id: str | None = None
    section_code: str | None = Field(default=None, max_length=50)


def _guard_database(db: Session) -> None:
    name = db.execute(text("SELECT current_database()")).scalar_one()
    if name != EXPECTED_DATABASE:
        raise HTTPException(
            503,
            f"Safety guard: expected {EXPECTED_DATABASE}; configured database is {name}. No file operation performed.",
        )


def _is_admin_user(db: Session, user: Any) -> bool:
    return bool(db.execute(
        text("""
            SELECT EXISTS (
                SELECT 1 FROM public.users u
                WHERE u.id = :uid AND u.is_active = TRUE
                  AND lower(u.role) IN ('admin', 'system_admin', 'super_admin')
            ) OR EXISTS (
                SELECT 1 FROM public.user_roles ur
                JOIN public.app_roles r ON r.id = ur.role_id AND r.is_active = TRUE
                WHERE ur.user_id = :uid
                  AND r.role_code IN ('SYSTEM_ADMIN', 'ADMIN', 'SUPER_ADMIN')
            )
        """),
        {"uid": user.id},
    ).scalar_one())


def _office_file_access_clause(alias: str = "f") -> str:
    """Object-level scope: owner/creator, active responsible post, or linked authorised DAK/task."""
    return f"""(
        {alias}.created_by_user_id::text = :uid
        OR {alias}.created_for_user_id::text = :uid
        OR EXISTS (
            SELECT 1 FROM public.user_post_assignments upa
            WHERE upa.user_id::text = :uid
              AND upa.post_id::text = {alias}.responsible_post_id::text
              AND upa.valid_to IS NULL
        )
        OR EXISTS (
            SELECT 1 FROM public.workflow_tasks wft
            WHERE lower(wft.target_type) IN ('office_file', 'office-file')
              AND wft.target_id::text = {alias}.id::text
              AND (
                wft.assigned_to_user_id::text = :uid
                OR EXISTS (
                    SELECT 1 FROM public.user_post_assignments wupa
                    WHERE wupa.user_id::text = :uid
                      AND wupa.post_id::text = wft.assigned_to_post_id::text
                      AND wupa.valid_to IS NULL
                )
              )
        )
        OR EXISTS (
            SELECT 1
            FROM public.document_receipts r
            WHERE r.office_file_id::text = {alias}.id::text
              AND (
                r.created_for_user_id::text = :uid
                OR EXISTS (
                    SELECT 1 FROM public.user_post_assignments rup
                    WHERE rup.user_id::text = :uid
                      AND rup.post_id::text = r.assigned_post_id::text
                      AND rup.valid_to IS NULL
                )
                OR EXISTS (
                    SELECT 1 FROM public.work_tasks wt
                    WHERE wt.receipt_id::text = r.id::text
                      AND wt.assigned_to_user_id::text = :uid
                )
              )
        )
    )"""


def _require_permission(db: Session, user: Any, permission: str) -> None:
    """Admin bypasses (matches Master Data behaviour); everyone else uses RBAC."""
    if _is_admin_user(db, user):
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
    db: Session, file_id: str, event_type: str, user_id: str, after: dict
) -> None:
    payload = dict(after)
    payload["_actor_user_id"] = user_id
    db.execute(
        text("""
        INSERT INTO public.workflow_events (target_type, target_id, event_type, event_at, after_data)
        VALUES ('office_file', :tid, :event, :at, CAST(:after AS jsonb))
    """),
        {
            "tid": file_id,
            "event": event_type,
            "at": datetime.now(UTC),
            "after": json.dumps(payload, default=str),
        },
    )


def _code3(value: str, label: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]", "", value or "")
    if len(cleaned) < 2:
        raise HTTPException(
            422,
            f"{label} name needs at least 2 letters/digits to build its 3-letter code.",
        )
    return cleaned[:3].upper()


def _resolve_address(
    db: Session, section_id: str, category_id: str, subcategory_id: str
) -> dict:
    sec = (
        db.execute(
            text("""
        SELECT id::text AS id, unit_code, unit_name FROM public.organization_units
        WHERE id::text=:id AND is_active=true
    """),
            {"id": section_id},
        )
        .mappings()
        .first()
    )
    if not sec:
        raise HTTPException(
            422,
            "Section not found or inactive. Create it under Master Data â†’ Organization Units with type SECTION.",
        )

    cat = (
        db.execute(
            text("""
        SELECT id::text AS id, category_name, section_id::text AS section_id
        FROM public.subject_categories
        WHERE id::text=:id AND is_active=true
    """),
            {"id": category_id},
        )
        .mappings()
        .first()
    )
    if not cat:
        raise HTTPException(422, "Main subject category not found or inactive.")
    if str(cat["section_id"] or "") != str(sec["id"]):
        raise HTTPException(
            422,
            "This main category belongs to a different section. Pick a category of the selected section.",
        )

    sub = (
        db.execute(
            text("""
        SELECT id::text AS id, subcategory_name, category_id::text AS category_id
        FROM public.subject_subcategories WHERE id::text=:id AND is_active=true
    """),
            {"id": subcategory_id},
        )
        .mappings()
        .first()
    )
    if not sub:
        raise HTTPException(422, "Sub category not found or inactive.")
    if str(sub["category_id"]) != str(cat["id"]):
        raise HTTPException(
            422,
            "The selected sub category does not belong to the selected main category.",
        )

    s3 = _code3(sec["unit_name"], "Section")
    c3 = _code3(cat["category_name"], "Main category")
    u3 = _code3(sub["subcategory_name"], "Sub category")
    return {
        "section_code3": s3,
        "category_code3": c3,
        "subcategory_code3": u3,
        "prefix": f"{s3}-{c3}-{u3}",
        "unit_code": sec["unit_code"],
    }


def _next_serial(db: Session, prefix: str, year: int) -> int:
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:k))"),
        {"k": f"smartdms-file:{prefix}:{year}"},
    )
    last = db.execute(
        text(r"""
        SELECT MAX(NULLIF(regexp_replace(file_number, '^.*-([0-9]+)$', '\1'), file_number)::bigint)
        FROM public.office_files WHERE file_number LIKE :pattern
    """),
        {"pattern": f"{prefix}-{year}-%"},
    ).scalar()
    return int(last or 0) + 1


# ---------------------------------------------------------------- masters
@router.get("/masters/{master_name}")
def file_masters(
    master_name: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    category_id: str | None = None,
    section_id: str | None = None,
    limit: int = Query(300, ge=1, le=500),
):
    _guard_database(db)
    _require_permission(db, user, "files.read")

    if master_name == "sections":
        rows = (
            db.execute(
                text("""
            SELECT id::text AS id, unit_name AS name, unit_code AS code
            FROM public.organization_units
            WHERE unit_type='SECTION' AND is_active=true ORDER BY unit_name LIMIT :limit
        """),
                {"limit": limit},
            )
            .mappings()
            .all()
        )

    elif master_name == "subject-subcategories":
        rows = (
            db.execute(
                text("""
            SELECT id::text AS id, subcategory_name, subcategory_name AS name,
                   category_id::text AS category_id
            FROM public.subject_subcategories
            WHERE is_active=true AND (CAST(:cid AS text) IS NULL OR category_id::text = :cid)
            ORDER BY subcategory_name LIMIT :limit
        """),
                {"cid": category_id, "limit": limit},
            )
            .mappings()
            .all()
        )

    elif master_name == "subject-categories":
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

    else:
        spec = FILE_MASTER_TABLES.get(master_name)
        if not spec:
            raise HTTPException(404, "Unknown file master")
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

    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.get("/organizations")
def file_organizations(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    limit: int = Query(300, ge=1, le=500),
):
    """Outside bodies only â€” for the 'Pertains to' block."""
    _guard_database(db)
    _require_permission(db, user, "files.read")
    rows = (
        db.execute(
            text("""
        SELECT id::text AS id, organization_name AS name, organization_code AS code
        FROM public.organizations
        WHERE is_active=true AND organization_name IS NOT NULL
        ORDER BY organization_name LIMIT :limit
    """),
            {"limit": limit},
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.get("/internal-offices")
def file_internal_offices(db: Annotated[Session, Depends(get_db)], user: Annotated[Any, Depends(get_current_user)], limit: int = Query(300, ge=1, le=500)):
    _guard_database(db)
    _require_permission(db, user, "files.read")
    rows = db.execute(text("""SELECT id::text AS id, unit_name AS name, unit_code AS code, unit_type FROM public.organization_units WHERE is_active=TRUE ORDER BY unit_name LIMIT :limit"""), {"limit": limit}).mappings().all()
    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.get("/contacts")
def file_contacts(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    organization_id: str | None = None,
    q: str | None = None,
    identity_scope: str | None = Query(None, pattern="^(INTERNAL|EXTERNAL)$"),
    limit: int = Query(300, ge=1, le=500),
):
    """Works with both the new organization_id FK and legacy free-text organization."""
    _guard_database(db)
    _require_permission(db, user, "files.read")

    org_name = ""
    if organization_id:
        org_name = (
            db.execute(
                text(
                    "SELECT organization_name FROM public.organizations WHERE id::text=:id"
                ),
                {"id": organization_id},
            ).scalar()
            or ""
        )

    rows = (
        db.execute(
            text("""
        SELECT c.id::text AS id, c.contact_name, c.contact_type,
               c.organization_id::text AS organization_id,
               COALESCE(o.organization_name, c.organization) AS organization,
               COALESCE(r.rank_name, c.designation, c.contact_rank) AS rank_label
        FROM public.contacts c
        LEFT JOIN public.organizations o ON o.id::text = c.organization_id::text
        LEFT JOIN public.ranks r ON r.id::text = c.rank_id::text
        WHERE c.is_active=true
          AND (CAST(:org AS text)=''
               OR c.organization_id::text = :org
               OR (c.organization_id IS NULL AND lower(COALESCE(c.organization,'')) = lower(:orgname)))
          AND (CAST(:q AS text)='' OR c.contact_name ILIKE :pattern)
          AND (CAST(:scope AS text)='' OR COALESCE(c.identity_scope, 'EXTERNAL')=:scope)
        ORDER BY c.contact_name LIMIT :limit
    """),
            {
                "org": organization_id or "",
                "orgname": org_name,
                "q": q or "",
                "pattern": f"%{q or ''}%",
                "scope": identity_scope or "",
                "limit": limit,
            },
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.get("/file-heads")
def list_file_heads(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    level: str | None = None,
    parent_id: str | None = None,
):
    """Kept for compatibility. No longer used in file numbering."""
    _guard_database(db)
    _require_permission(db, user, "files.read")
    query = "SELECT id::text AS id, head_code, head_name, level, parent_id::text FROM public.file_heads WHERE is_active=true"
    params: dict[str, Any] = {}
    if level:
        query += " AND level=:level"
        params["level"] = level
    if parent_id:
        query += " AND parent_id::text=:pid"
        params["pid"] = parent_id
    rows = db.execute(text(query + " ORDER BY head_name"), params).mappings().all()
    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.get("/suggest")
def suggest_files(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    section_id: str | None = None,
    category_id: str | None = None,
    subcategory_id: str | None = None,
    q: str | None = None,
    limit: int = Query(100, ge=1, le=300),
):
    """THE scoped dropdown for Dak Register / Drafts / Tasks / Direct Upload."""
    _guard_database(db)
    _require_permission(db, user, "files.read")
    rows = (
        db.execute(
            text(f"""
        SELECT f.id::text AS id, f.file_number, f.file_title,
               f.section_code3, f.category_code3, f.subcategory_code3,
               f.pertains_to_type, f.pertains_to_contact_id::text AS pertains_to_contact_id,
               f.pertains_to_unit_id, f.pertains_to_name_snapshot,
               f.pertains_to_rank_snapshot, f.pertains_to_org_snapshot,
               ou.unit_name AS section_name, sc.category_name AS subject_category,
               ss.subcategory_name AS subcategory
        FROM public.office_files f
        LEFT JOIN public.organization_units ou ON ou.id::text = f.section_id::text
        LEFT JOIN public.subject_categories sc ON sc.id::text = f.subject_category_id::text
        LEFT JOIN public.subject_subcategories ss ON ss.id::text = f.subcategory_id::text
        WHERE f.file_status='ACTIVE'
          AND ({_office_file_access_clause("f")})
          AND (CAST(:section_id AS text)='' OR f.section_id::text = :section_id)
          AND (CAST(:category_id AS text)='' OR f.subject_category_id::text = :category_id)
          AND (CAST(:subcategory_id AS text)='' OR f.subcategory_id::text = :subcategory_id)
          AND (CAST(:q AS text)='' OR f.file_number ILIKE :pattern OR f.file_title ILIKE :pattern)
        ORDER BY f.file_number DESC LIMIT :limit
    """),
            {
                "section_id": section_id or "",
                "category_id": category_id or "",
                "subcategory_id": subcategory_id or "",
                "q": q or "",
                "pattern": f"%{q or ''}%",
                "limit": limit,
                "uid": str(user.id),
            },
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.get("")
def list_files(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    q: str | None = None,
    status: str | None = None,
    section_id: str | None = None,
    category_id: str | None = None,
    subcategory_id: str | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    _guard_database(db)
    _require_permission(db, user, "files.read")
    params = {
        "q": q or "",
        "pattern": f"%{q or ''}%",
        "status": status or "",
        "section_id": section_id or "",
        "category_id": category_id or "",
        "subcategory_id": subcategory_id or "",
        "uid": str(user.id),
    }
    where_sql = _LIST_WHERE
    if not _is_admin_user(db, user):
        where_sql += f" AND {_office_file_access_clause('f')}"
    rows = (
        db.execute(
            text(f"""
        SELECT f.id::text AS id, f.file_number, f.file_title, f.file_status, f.file_type,
               f.file_nature, f.opened_on, f.computer_number,
               f.section_id::text AS section_id,
               f.subject_category_id::text AS category_id,
               f.subcategory_id::text AS subcategory_id,
               f.section_code3, f.category_code3, f.subcategory_code3,
               f.pertains_to_type, f.pertains_to_contact_id::text AS pertains_to_contact_id,
               f.pertains_to_unit_id, f.pertains_to_name_snapshot AS pertains_to_name,
               f.pertains_to_rank_snapshot, f.pertains_to_org_snapshot,
               ou.unit_name AS section_name, sc.category_name AS subject_category,
               ss.subcategory_name AS subcategory,
               sec.classification_name AS security_classification
        FROM public.office_files f
        LEFT JOIN public.organization_units ou ON ou.id::text = f.section_id::text
        LEFT JOIN public.subject_categories sc ON sc.id::text = f.subject_category_id::text
        LEFT JOIN public.subject_subcategories ss ON ss.id::text = f.subcategory_id::text
        LEFT JOIN public.security_classifications sec ON sec.id::text = f.security_classification_id::text
        {where_sql}
        ORDER BY f.opened_on DESC NULLS LAST, f.file_number DESC
        LIMIT :limit OFFSET :offset
    """),
            {**params, "limit": limit, "offset": offset},
        )
        .mappings()
        .all()
    )
    total = db.execute(
        text(f"SELECT COUNT(*) FROM public.office_files f {where_sql}"), params
    ).scalar_one()
    return {
        "items": [dict(r) for r in rows],
        "count": int(total),
        "limit": limit,
        "offset": offset,
    }


@router.get("/pertains-to/summary")
def pertains_to_summary(db: Annotated[Session, Depends(get_db)], user: Annotated[Any, Depends(get_current_user)]):
    _guard_database(db)
    _require_permission(db, user, "files.read")
    scope = "" if _is_admin_user(db, user) else f"AND {_office_file_access_clause('office_files')}"
    rows = db.execute(text(f"""
        SELECT COALESCE(pertains_to_type, 'NONE') AS pertains_to_type,
               COALESCE(pertains_to_contact_id::text, pertains_to_unit_id, '') AS identity_id,
               pertains_to_name_snapshot AS name, pertains_to_rank_snapshot AS rank,
               pertains_to_org_snapshot AS organization, COUNT(*)::int AS file_count,
               json_agg(json_build_object('id', id::text, 'file_number', file_number,
                   'file_title', file_title, 'file_status', file_status)
                   ORDER BY opened_on DESC, file_number DESC) AS files
        FROM public.office_files
        WHERE pertains_to_name_snapshot IS NOT NULL {scope}
        GROUP BY COALESCE(pertains_to_type, 'NONE'),
                 COALESCE(pertains_to_contact_id::text, pertains_to_unit_id, ''),
                 pertains_to_name_snapshot, pertains_to_rank_snapshot, pertains_to_org_snapshot
        ORDER BY name
    """), {"uid": str(user.id)}).mappings().all()
    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.get("/{file_id}")
def get_file(
    file_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "files.read")
    row = (
        db.execute(
            text("""
        SELECT f.*, sc.category_name AS subject_category, ss.subcategory_name AS subcategory,
               ou.unit_name AS section_name, rc.category_name AS retention_category,
               sec.classification_name AS security_classification, l.language_name AS language
        FROM public.office_files f
        LEFT JOIN public.subject_categories sc ON sc.id::text=f.subject_category_id::text
        LEFT JOIN public.subject_subcategories ss ON ss.id::text=f.subcategory_id::text
        LEFT JOIN public.organization_units ou ON ou.id::text=f.section_id::text
        LEFT JOIN public.retention_categories rc ON rc.id::text=f.retention_category_id::text
        LEFT JOIN public.security_classifications sec ON sec.id::text=f.security_classification_id::text
        LEFT JOIN public.languages l ON l.id::text=f.language_id::text
        WHERE f.id::text=:id
    """),
            {"id": file_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise HTTPException(404, "Office file not found")
    if not _is_admin_user(db, user):
        allowed = db.execute(
            text(f"SELECT 1 FROM public.office_files f WHERE f.id::text = :id AND {_office_file_access_clause('f')}"),
            {"id": file_id, "uid": str(user.id)},
        ).first()
        if not allowed:
            raise HTTPException(404, "Office file not found")
    data = dict(row)

    data["linked_daks"] = [
        dict(r)
        for r in db.execute(
            text("""
        SELECT id, diary_number, subject, sender_name_snapshot, receipt_status, created_at
        FROM public.document_receipts WHERE office_file_id::text=:fid ORDER BY created_at DESC
    """),
            {"fid": file_id},
        )
        .mappings()
        .all()
    ]

    data["linked_notes"] = [
        dict(r)
        for r in db.execute(
            text("""
        SELECT n.id, n.note_number, n.note_type, n.note_title, n.note_status,
               nv.content_plain_text, nv.version_number, n.created_at, n.confirmed_at
        FROM public.office_notes n
        LEFT JOIN public.note_versions nv ON nv.id=n.current_version_id
        WHERE n.office_file_id::text=:fid ORDER BY n.note_number
    """),
            {"fid": file_id},
        )
        .mappings()
        .all()
    ]

    data["linked_drafts"] = [
        dict(r)
        for r in db.execute(
            text("""
        SELECT id, draft_number, draft_title, draft_status, created_at
        FROM public.drafts WHERE office_file_id::text=:fid ORDER BY created_at DESC
    """),
            {"fid": file_id},
        )
        .mappings()
        .all()
    ]

    data["documents"] = [
        dict(r)
        for r in db.execute(
            text("""
        SELECT cd.id::text AS id, cd.original_filename, cd.mime_type, cd.file_size_bytes,
               cd.context_type, cd.context_id, cd.retention_type, cd.attachment_role,
               cd.es_index_status, cd.created_at,
               COALESCE(cd.office_file_id::text, da.office_file_id::text,
                        dr.office_file_id::text) AS office_file_id
        FROM public.central_documents cd
        LEFT JOIN public.document_assets da ON da.id::text = cd.id::text
        LEFT JOIN public.work_task_notes tn
          ON upper(cd.context_type) = 'TASK_NOTE'
         AND tn.id::text = cd.context_id::text
        LEFT JOIN public.work_tasks wt
          ON (
               upper(cd.context_type) = 'TASK'
               AND wt.id::text = cd.context_id::text
             )
             OR (
               upper(cd.context_type) = 'TASK_NOTE'
               AND wt.id = tn.task_id
             )
        LEFT JOIN public.document_receipts dr
          ON dr.id::text = CASE
               WHEN upper(cd.context_type) = 'DAK'
                 THEN cd.context_id::text
               ELSE wt.receipt_id::text
             END
        WHERE COALESCE(cd.office_file_id::text, da.office_file_id::text,
                       dr.office_file_id::text) = :fid
        ORDER BY cd.created_at DESC
    """),
            {"fid": file_id},
        )
        .mappings()
        .all()
    ]

    return {"file": data}


@router.post("", status_code=201)
def create_file(
    payload: OfficeFileCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "files.create")
    data = payload.model_dump()

    ftype = (data.get("file_type") or "SFS").strip()
    if ftype not in FILE_TYPES:
        raise HTTPException(422, "file_type must be SFS or Non-SFS.")
    data["file_type"] = ftype

    nature = (data.get("file_nature") or "Physical").strip().title()
    if nature not in {"Physical", "Digital"}:
        raise HTTPException(422, "file_nature must be Physical or Digital.")
    data["file_nature"] = nature

    address = _resolve_address(
        db, data["section_id"], data["subject_category_id"], data["subcategory_id"]
    )
    prefix = address["prefix"]
    year = int(data.get("file_year") or date.today().year)
    if not 1900 <= year <= 2100:
        raise HTTPException(422, "file_year must be between 1900 and 2100.")

    # Resolve one external contact or one internal office; never both.
    identity_type = (data.get("pertains_to_type") or ("EXTERNAL" if data.get("pertains_to_contact_id") else "NONE")).upper()
    if identity_type not in {"NONE", "EXTERNAL", "INTERNAL"}:
        raise HTTPException(422, "pertains_to_type must be EXTERNAL or INTERNAL.")
    if identity_type == "EXTERNAL" and data.get("pertains_to_unit_id"):
        raise HTTPException(422, "Choose either an external contact or an internal office.")
    if identity_type == "INTERNAL" and data.get("pertains_to_contact_id") and data.get("pertains_to_unit_id"):
        raise HTTPException(422, "Choose either an internal officer or an internal office, not both.")
    data["pertains_to_type"] = identity_type
    data["pertains_to_organization_id"] = None
    data["pertains_to_name_snapshot"] = None
    data["pertains_to_rank_snapshot"] = None
    data["pertains_to_org_snapshot"] = None
    if identity_type == "EXTERNAL":
        if not data.get("pertains_to_contact_id"):
            raise HTTPException(422, "Select an external contact.")
        contact = db.execute(text("""
            SELECT c.id::text AS id, c.contact_name, c.organization_id::text AS organization_id,
                   COALESCE(r.rank_name, c.designation, c.contact_rank) AS rank_label,
                   COALESCE(o.organization_name, c.organization) AS org_label
            FROM public.contacts c LEFT JOIN public.organizations o ON o.id::text = c.organization_id::text
            LEFT JOIN public.ranks r ON r.id::text = c.rank_id::text
            WHERE c.id::text=:id AND c.is_active=true
              AND COALESCE(c.identity_scope, 'EXTERNAL')='EXTERNAL'
        """), {"id": data["pertains_to_contact_id"]}).mappings().first()
        if not contact:
            raise HTTPException(422, "Selected contact not found or inactive.")
        data["pertains_to_organization_id"] = contact["organization_id"]
        data["pertains_to_name_snapshot"] = contact["contact_name"]
        data["pertains_to_rank_snapshot"] = contact["rank_label"]
        data["pertains_to_org_snapshot"] = contact["org_label"]
        data["pertains_to_unit_id"] = None
    elif identity_type == "INTERNAL":
        if data.get("pertains_to_contact_id"):
            contact = db.execute(text("""
                SELECT c.id::text AS id, c.contact_name, c.organization_unit_id,
                       COALESCE(r.rank_name, c.designation, c.contact_rank) AS rank_label,
                       ou.unit_name AS unit_name
                FROM public.contacts c
                LEFT JOIN public.ranks r ON r.id::text=c.rank_id::text
                LEFT JOIN public.organization_units ou ON ou.id::text=c.organization_unit_id
                WHERE c.id::text=:id AND c.is_active=TRUE
                  AND COALESCE(c.identity_scope, 'EXTERNAL')='INTERNAL'
            """), {"id": data["pertains_to_contact_id"]}).mappings().first()
            if not contact:
                raise HTTPException(422, "Selected internal contact not found or inactive.")
            data["pertains_to_name_snapshot"] = contact["contact_name"]
            data["pertains_to_rank_snapshot"] = contact["rank_label"]
            data["pertains_to_org_snapshot"] = contact["unit_name"]
            data["pertains_to_unit_id"] = contact["organization_unit_id"]
        elif data.get("pertains_to_unit_id"):
            unit = db.execute(text("""
                SELECT id::text AS id, unit_name, unit_type FROM public.organization_units
                WHERE id::text=:id AND is_active=TRUE
            """), {"id": data["pertains_to_unit_id"]}).mappings().first()
            if not unit:
                raise HTTPException(422, "Selected internal office not found or inactive.")
            data["pertains_to_unit_id"] = unit["id"]
            data["pertains_to_contact_id"] = None
            data["pertains_to_name_snapshot"] = unit["unit_name"]
            data["pertains_to_org_snapshot"] = unit["unit_type"]
        else:
            raise HTTPException(422, "Select an internal officer or office.")
    else:
        data["pertains_to_contact_id"] = None
        data["pertains_to_unit_id"] = None

    try:
        if ftype == "SFS":
            base = (data.get("file_number") or "").strip()
            if not base:
                raise HTTPException(
                    422,
                    "SFS requires your base file number. The system adds the code prefix.",
                )
            if not BASE_NUMBER_PATTERN.fullmatch(base):
                raise HTTPException(
                    422,
                    "Base number may only contain letters, digits and _ - / . (no spaces).",
                )
            final_number = f"{prefix}-{base}"
        else:
            serial = _next_serial(db, prefix, year)
            final_number = f"{prefix}-{year}-{serial:05d}"

        duplicate = db.execute(
            text(
                "SELECT 1 FROM public.office_files WHERE lower(btrim(file_number))=lower(btrim(:fn))"
            ),
            {"fn": final_number},
        ).scalar()
        if duplicate:
            raise HTTPException(409, f"File number '{final_number}' already exists.")

        data["file_number"] = final_number
        data["file_year"] = year
        data["section_code3"] = address["section_code3"]
        data["category_code3"] = address["category_code3"]
        data["subcategory_code3"] = address["subcategory_code3"]
        data["section_code"] = data.get("section_code") or address["unit_code"]
        data["created_by_user_id"] = str(user.id)
        data["file_status"] = "ACTIVE"

        names = ",".join(data.keys())
        values = ",".join(f":{c}" for c in data.keys())
        row = (
            db.execute(
                text(
                    f"INSERT INTO public.office_files ({names}) VALUES ({values}) RETURNING *"
                ),
                data,
            )
            .mappings()
            .one()
        )
        _audit(db, str(row["id"]), "OFFICE_FILE_OPENED", str(user.id), dict(row))
        db.commit()
        return dict(row)
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            409, f"File number or reference rejected by the database: {exc.orig}"
        ) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(422, f"Office file could not be saved: {exc}") from exc

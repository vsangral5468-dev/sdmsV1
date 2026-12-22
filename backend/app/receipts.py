"""Incoming Dak (receipt) register.

Rules enforced here:
  * Every Dak MUST be linked to an ACTIVE Office File whose Section +
    Main Category exactly match the Dak's own selection.
  * Subcategory is for Dak classification only; it does NOT restrict
    which Office File can be selected.
  * Diary number = DAK/{year}/{6-digit seq}, advisory-locked per year.
  * purpose=ACTIONABLE only FLAGS the dak. The work task is created later,
    at marking time, when a real user is chosen.
Guarded to smartdms_rebuild.
"""

import json
import os
from datetime import UTC, date, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import get_db
from app.current_user import get_current_user
from app.database_safety import require_configured_database

router = APIRouter(prefix="/api/receipts", tags=["Dak Register"])
EXPECTED_DATABASE = "smartdms_rebuild"
DIARY_PREFIX = os.getenv("DAK_DIARY_PREFIX", "DAK")
PURPOSES = {"FOR_INFORMATION", "ACTIONABLE"}

# REMOVED: "subject-categories" from here, as it's now scoped to files/sections
MASTER_TABLES = {
    "communication-types": ("communication_types", "type_name"),
    "delivery-modes": ("delivery_modes", "mode_name"),
    "sender-types": ("sender_types", "type_name"),
    "security-classifications": ("security_classifications", "classification_name"),
    "languages": ("languages", "language_name"),
}


class ReceiptCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    nature_of_receipt: str = Field(default="Physical", max_length=20)
    document_title: str = Field(min_length=1, max_length=500)
    subject: str = Field(min_length=1, max_length=500)
    diary_received_date: date
    security_classification_id: str = Field(min_length=1)
    received_at: datetime | None = None
    letter_reference_number: str | None = Field(default=None, max_length=250)
    letter_date: date | None = None
    due_date: date | None = None
    subject_description: str | None = None
    sender_type_id: str | None = None
    sender_contact_id: str | None = None
    sender_identity_type: str | None = Field(default=None, max_length=20)
    sender_unit_id: str | None = None
    sender_name_snapshot: str | None = Field(default=None, max_length=200)
    sender_designation_snapshot: str | None = Field(default=None, max_length=200)
    sender_organization_snapshot: str | None = Field(default=None, max_length=250)
    language_id: str | None = None
    section_id: str | None = None
    category_id: str | None = None
    subcategory_id: str | None = None
    office_file_id: str | None = None
    purpose: str = Field(default="FOR_INFORMATION", max_length=30)
    communication_type_id: str | None = None
    delivery_mode_id: str | None = None
    enclosure_details: str | None = None
    remarks: str | None = None
    created_for_user_id: str | None = None
    assigned_post_id: str | None = None


def _guard_database(db: Session) -> None:
    require_configured_database(db, "receipt operation")


def _is_admin_user(db: Session, user: Any) -> bool:
    return bool(db.execute(
        text("""
            SELECT EXISTS (
                SELECT 1 FROM public.users u
                WHERE u.id = :uid AND u.is_active = TRUE
                  AND lower(u.role) IN ('admin', 'system_admin', 'super_admin')
            ) OR EXISTS (
                SELECT 1
                FROM public.user_roles ur
                JOIN public.app_roles r ON r.id = ur.role_id AND r.is_active = TRUE
                WHERE ur.user_id = :uid
                  AND upper(r.role_code) IN ('ADMIN', 'SYSTEM_ADMIN', 'SUPER_ADMIN')
            )
        """),
        {"uid": user.id},
    ).scalar_one())


def _require_receipt_access(db: Session, receipt_id: str, user: Any) -> None:
    if _is_admin_user(db, user):
        return
    accessible = db.execute(
        text("""
            SELECT 1
            FROM public.document_receipts r
            WHERE r.id::text = :rid
              AND (
                  r.created_for_user_id::text = :uid
                  OR EXISTS (
                      SELECT 1 FROM public.work_tasks wt
                      WHERE wt.receipt_id::text = r.id::text
                        AND wt.assigned_to_user_id::text = :uid
                  )
                  OR EXISTS (
                      SELECT 1 FROM public.user_post_assignments upa
                      WHERE upa.user_id::text = :uid
                        AND upa.post_id::text = r.assigned_post_id::text
                        AND upa.valid_to IS NULL
                  )
              )
            LIMIT 1
        """),
        {"rid": receipt_id, "uid": str(user.id)},
    ).scalar()
    if not accessible:
        raise HTTPException(status_code=404, detail="Receipt not found")


def _require_permission(db: Session, user: Any, permission: str) -> None:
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
    db: Session, receipt_id: str, event_type: str, user_id: str, after: dict
) -> None:
    payload = dict(after)
    payload["_actor_user_id"] = user_id
    db.execute(
        text("""
        INSERT INTO receipt_audit_events (receipt_id, event_type, actor_user_id, event_at, after_data)
        VALUES (CAST(:rid AS uuid), :event, :actor, :at, CAST(:after AS jsonb))
    """),
        {
            "rid": receipt_id,
            "event": event_type,
            "actor": user_id,
            "after": json.dumps(payload, default=str),
            "at": datetime.now(UTC),
        },
    )


def _next_diary_number(db: Session, year: int) -> str:
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:k))"),
        {"k": f"smartdms-dak:{DIARY_PREFIX}:{year}"},
    )
    last = db.execute(
        text(r"""
        SELECT MAX(NULLIF(regexp_replace(diary_number, '^.*\/([0-9]+)$', '\1'), diary_number)::bigint)
        FROM public.document_receipts WHERE diary_number LIKE :pattern
    """),
        {"pattern": f"{DIARY_PREFIX}/{year}/%"},
    ).scalar()
    return f"{DIARY_PREFIX}/{year}/{int(last or 0) + 1:06d}"


# ==============================================================================
# MASTERS  (specific routes ABOVE /{receipt_id})
# ==============================================================================


@router.get("/masters/{master_name}")
def receipt_masters(
    master_name: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    section_id: str | None = None,
    limit: int = Query(300, ge=1, le=500),
):
    _guard_database(db)
    _require_permission(db, user, "dak.read")

    if master_name == "organization-units":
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
        return {"items": [dict(r) for r in rows], "count": len(rows)}

    # Subject categories are now fetched dynamically based on the file/section context
    # If the frontend still requests this, we return categories scoped to the section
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
        return {"items": [dict(r) for r in rows], "count": len(rows)}

    spec = MASTER_TABLES.get(master_name)
    if not spec:
        raise HTTPException(404, "Unknown receipt master")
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


@router.get("/subcategories")
def list_subcategories(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    category_id: str = Query(..., description="Parent subject category id"),
):
    _guard_database(db)
    _require_permission(db, user, "dak.read")
    rows = (
        db.execute(
            text("""
        SELECT id::text AS id, subcategory_name, subcategory_name AS name,
               category_id::text AS category_id
        FROM public.subject_subcategories
        WHERE is_active=true AND category_id::text = :cid
        ORDER BY subcategory_name LIMIT 300
    """),
            {"cid": category_id},
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows], "count": len(rows)}


# ==============================================================================
# LIST / DETAIL
# ==============================================================================


@router.get("")
def list_receipts(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    q: str | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    _guard_database(db)
    _require_permission(db, user, "dak.read")
    pattern = f"%{q or ''}%"
    admin = _is_admin_user(db, user)
    access_sql = "" if admin else """
        AND (
            r.created_for_user_id::text = :uid
            OR EXISTS (
                SELECT 1 FROM public.work_tasks wt
                WHERE wt.receipt_id::text = r.id::text
                  AND wt.assigned_to_user_id::text = :uid
            )
            OR EXISTS (
                SELECT 1 FROM public.user_post_assignments upa
                WHERE upa.user_id::text = :uid
                  AND upa.post_id::text = r.assigned_post_id::text
                  AND upa.valid_to IS NULL
            )
        )
    """
    params = {
        "q": q or "", "pattern": pattern, "limit": limit, "offset": offset,
        **({} if admin else {"uid": str(user.id)}),
    }
    rows = (
        db.execute(
            text(f"""
        SELECT r.id::text AS id, r.diary_number, r.nature_of_receipt, r.document_title,
               r.subject, r.sender_name_snapshot, r.sender_organization_snapshot,
               r.diary_received_date, r.received_at, r.receipt_status, r.purpose,
               r.office_file_id, f.file_number AS office_file_number
        FROM public.document_receipts r
        LEFT JOIN public.office_files f ON f.id::text = r.office_file_id::text
        WHERE (CAST(:q AS text) = ''
               OR r.diary_number ILIKE :pattern
               OR r.subject ILIKE :pattern
               OR r.document_title ILIKE :pattern
               OR r.sender_name_snapshot ILIKE :pattern)
        {access_sql}
        ORDER BY r.created_at DESC NULLS LAST, r.diary_number DESC
        LIMIT :limit OFFSET :offset
    """),
            params,
        )
        .mappings()
        .all()
    )
    total = db.execute(
        text(f"""
        SELECT COUNT(*) FROM public.document_receipts r
        WHERE (CAST(:q AS text) = ''
               OR r.diary_number ILIKE :pattern
               OR r.subject ILIKE :pattern
               OR r.document_title ILIKE :pattern
               OR r.sender_name_snapshot ILIKE :pattern)
        {access_sql}
    """),
        {"q": q or "", "pattern": pattern, **({} if admin else {"uid": str(user.id)})},
    ).scalar_one()
    return {
        "items": [dict(r) for r in rows],
        "count": int(total),
        "limit": limit,
        "offset": offset,
    }


@router.get("/{receipt_id}")
def get_receipt(
    receipt_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "dak.read")
    _require_receipt_access(db, receipt_id, user)
    row = (
        db.execute(
            text("""
        SELECT r.*, f.file_number AS office_file_number, f.file_title AS office_file_title,
               ou.unit_name AS section_name, sc.category_name AS subject_category,
               ss.subcategory_name AS subcategory
        FROM public.document_receipts r
        LEFT JOIN public.office_files f ON f.id::text = r.office_file_id::text
        LEFT JOIN public.organization_units ou ON ou.id::text = r.section_id::text
        LEFT JOIN public.subject_categories sc ON sc.id::text = r.category_id::text
        LEFT JOIN public.subject_subcategories ss ON ss.id::text = r.subcategory_id::text
        WHERE r.id::text = :id
    """),
            {"id": receipt_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise HTTPException(404, "Receipt not found")
    data = dict(row)

    attachment_rows = db.execute(
        text("""
        SELECT ra.id::text AS id, ra.original_filename, ra.mime_type, ra.file_extension,
               ra.file_size_bytes, ra.attachment_role, ra.is_primary, ra.page_count,
               ra.uploaded_at, ra.scan_status, ra.ocr_status,
               cd.id::text AS document_asset_id,
               cd.retention_type,
               CASE WHEN cd.id IS NOT NULL
                    THEN '/api/ingestion/files/' || cd.id::text
                    ELSE NULL
               END AS open_path
        FROM public.receipt_attachments ra
        LEFT JOIN public.central_documents cd
          ON cd.file_path = ra.storage_key
        WHERE ra.receipt_id::text = :rid
        ORDER BY ra.uploaded_at
        """),
        {"rid": receipt_id},
    ).mappings().all()

    # Include indexed DAK documents as well; deduplicate against receipt_attachments.
    known_assets = {str(row["document_asset_id"]) for row in attachment_rows if row["document_asset_id"]}
    indexed_rows = db.execute(
        text("""
        SELECT cd.id::text AS id, cd.original_filename, cd.mime_type,
               cd.file_extension, cd.file_size_bytes, cd.attachment_role,
               false AS is_primary, cd.page_count, cd.created_at AS uploaded_at,
               NULL::text AS scan_status, NULL::text AS ocr_status,
               cd.id::text AS document_asset_id, cd.retention_type,
               '/api/ingestion/files/' || cd.id::text AS open_path
        FROM public.central_documents cd
        WHERE upper(cd.context_type) = 'DAK'
          AND cd.context_id::text = :rid
        ORDER BY cd.created_at
        """),
        {"rid": receipt_id},
    ).mappings().all()
    data["attachments"] = [dict(row) for row in attachment_rows]
    data["attachments"].extend(
        dict(row) for row in indexed_rows
        if str(row["document_asset_id"]) not in known_assets
    )

    data["movements"] = [
        dict(r)
        for r in db.execute(
            text("""
        SELECT m.id::text AS id, m.to_post_id::text AS to_post_id, m.action_id::text AS action_id, 
               m.priority_id::text AS priority_id, m.assigned_at, m.due_at, m.instructions, 
               m.movement_status, m.received_by_user_id::text AS received_by_user_id, 
               m.received_at, m.completed_at, p.post_name AS to_post_name,
               wa.action_name, pl.priority_name, sb.username AS sent_by_username
        FROM public.receipt_movements m
        LEFT JOIN public.organization_posts p ON p.id::text = m.to_post_id
        LEFT JOIN public.workflow_actions wa ON wa.id::text = m.action_id
        LEFT JOIN public.priority_levels pl ON pl.id::text = m.priority_id
        LEFT JOIN public.users sb ON sb.id::text = m.sent_by_user_id
        WHERE m.receipt_id::text = :rid
        ORDER BY m.created_at DESC
    """),
            {"rid": receipt_id},
        )
        .mappings()
        .all()
    ]

    return {
        "receipt": data,
        "attachments": data["attachments"],
        "movements": data["movements"],
    }


# ==============================================================================
# CREATE
# ==============================================================================


@router.post("", status_code=201)
def create_receipt(
    payload: ReceiptCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "dak.create")
    data = payload.model_dump()

    purpose = (data.get("purpose") or "FOR_INFORMATION").strip().upper()
    if purpose not in PURPOSES:
        raise HTTPException(422, "purpose must be FOR_INFORMATION or ACTIONABLE.")
    data["purpose"] = purpose

    # ---- Routing address is mandatory -------------------------------------
    for field, label in (
        ("section_id", "Section"),
        ("category_id", "Main Subject Category"),
    ):
        if not data.get(field):
            raise HTTPException(
                422,
                f"{label} is required. It decides which office files this Dak can join.",
            )

    cat_row = (
        db.execute(
            text(
                "SELECT section_id::text AS section_id FROM public.subject_categories WHERE id::text=:id"
            ),
            {"id": data["category_id"]},
        )
        .mappings()
        .first()
    )
    if not cat_row or str(cat_row["section_id"] or "") != str(data["section_id"]):
        raise HTTPException(
            422, "The selected Main Category does not belong to the selected Section."
        )

    # ---- Office File is COMPULSORY and must match Section + Category ONLY ---
    if not data.get("office_file_id"):
        raise HTTPException(
            422,
            "Every Dak must be linked to an Office File. Pick one from the filtered list, "
            "or open a new file first.",
        )

    # REMOVED subcategory_id from this SELECT query
    file_row = (
        db.execute(
            text("""
        SELECT id::text AS id, file_number, file_status,
               section_id::text AS section_id, subject_category_id::text AS category_id
        FROM public.office_files WHERE id::text = :fid
    """),
            {"fid": data["office_file_id"]},
        )
        .mappings()
        .first()
    )

    if not file_row:
        raise HTTPException(422, "Selected office file does not exist.")
    if file_row["file_status"] != "ACTIVE":
        raise HTTPException(
            422,
            f"Office file {file_row['file_number']} is {file_row['file_status']}. Only ACTIVE files accept new Dak.",
        )

    # REMOVED subcategory_id from this matching check
    if (
        file_row["section_id"] != data["section_id"]
        or file_row["category_id"] != data["category_id"]
    ):
        raise HTTPException(
            422,
            "The selected office file does not match this Dak's Section or Subject Category. "
            "Choose a file from the filtered dropdown.",
        )

    # ---- Sender identity is separate from the linked file's Pertains To ----
    sender_kind = (data.get("sender_identity_type") or ("CONTACT" if data.get("sender_contact_id") else "NONE")).upper()
    if sender_kind not in {"NONE", "CONTACT", "INTERNAL_OFFICE"}:
        raise HTTPException(422, "sender_identity_type must be CONTACT or INTERNAL_OFFICE.")
    data["sender_identity_type"] = sender_kind
    if sender_kind == "INTERNAL_OFFICE":
        if not data.get("sender_unit_id"):
            raise HTTPException(422, "Select an internal sender office.")
        if data.get("sender_contact_id"):
            raise HTTPException(422, "Choose either a sender contact or an internal office.")
        unit = db.execute(text("""
            SELECT unit_name, unit_type FROM public.organization_units
            WHERE id::text=:id AND is_active=TRUE
        """), {"id": data["sender_unit_id"]}).mappings().first()
        if not unit:
            raise HTTPException(422, "Selected sender office not found or inactive.")
        data["sender_name_snapshot"] = data.get("sender_name_snapshot") or unit["unit_name"]
        data["sender_designation_snapshot"] = data.get("sender_designation_snapshot") or unit["unit_type"]
        data["sender_organization_snapshot"] = data.get("sender_organization_snapshot") or unit["unit_name"]
    elif sender_kind == "CONTACT" and data.get("sender_contact_id"):
        contact = db.execute(text("""
            SELECT c.contact_name,
                   COALESCE(r.rank_name, c.designation, c.contact_rank) AS rank_label,
                   COALESCE(o.organization_name, c.organization) AS org_label
            FROM public.contacts c
            LEFT JOIN public.organizations o ON o.id::text = c.organization_id::text
            LEFT JOIN public.ranks r ON r.id::text = c.rank_id::text
            WHERE c.id::text = :id AND c.is_active=true
        """), {"id": data["sender_contact_id"]}).mappings().first()
        if not contact:
            raise HTTPException(422, "Selected sender contact not found or inactive.")
        data["sender_name_snapshot"] = data.get("sender_name_snapshot") or contact["contact_name"]
        data["sender_designation_snapshot"] = data.get("sender_designation_snapshot") or contact["rank_label"]
        data["sender_organization_snapshot"] = data.get("sender_organization_snapshot") or contact["org_label"]
        data["sender_unit_id"] = None
    else:
        data["sender_contact_id"] = None
        data["sender_unit_id"] = None

    try:
        year = (data.get("diary_received_date") or date.today()).year
        data["diary_number"] = _next_diary_number(db, year)
        data["receipt_status"] = "REGISTERED"
        data["created_by_user_id"] = str(user.id)

        clean = {k: v for k, v in data.items() if v is not None}
        names = ",".join(clean.keys())
        values = ",".join(f":{c}" for c in clean)
        row = (
            db.execute(
                text(
                    f"INSERT INTO public.document_receipts ({names}) VALUES ({values}) RETURNING *"
                ),
                clean,
            )
            .mappings()
            .one()
        )
        _audit(db, str(row["id"]), "RECEIPT_REGISTERED", str(user.id), dict(row))
        db.commit()

        return dict(row)
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            409, f"Receipt rejected by the database: {exc.orig}"
        ) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(422, f"Receipt could not be saved: {exc}") from exc
@router.post("/{receipt_id}/convert-to-actionable")
def convert_to_actionable(
    receipt_id: str,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "dak.mark")

    try:
        # Lock the receipt so two conversion requests cannot race.
        current = (
            db.execute(
                text("""
                    SELECT id::text AS id, purpose, record_version
                    FROM public.document_receipts
                    WHERE id::text = :id
                    FOR UPDATE
                """),
                {"id": receipt_id},
            )
            .mappings()
            .first()
        )

        if not current:
            raise HTTPException(404, "Receipt not found.")

        old_purpose = str(current["purpose"] or "").upper()

        if old_purpose == "ACTIONABLE":
            raise HTTPException(
                409, "This DAK is already Action Required."
            )

        if old_purpose != "FOR_INFORMATION":
            raise HTTPException(
                409, "Only a Record Only DAK can be converted."
            )

        now = datetime.now(UTC)

        updated = (
            db.execute(
                text("""
                    UPDATE public.document_receipts
                    SET purpose = 'ACTIONABLE',
                        updated_at = :now,
                        updated_by_user_id = :uid,
                        record_version = record_version + 1
                    WHERE id::text = :id
                    RETURNING id::text AS id, diary_number, purpose,
                              receipt_status, record_version, updated_at
                """),
                {
                    "id": receipt_id,
                    "uid": str(user.id),
                    "now": now,
                },
            )
            .mappings()
            .one()
        )

        db.execute(
            text("""
                INSERT INTO public.receipt_audit_events (
                    receipt_id, event_type, actor_user_id, event_at,
                    before_data, after_data, client_ip
                )
                VALUES (
                    CAST(:rid AS uuid),
                    'DISPOSITION_CHANGED_TO_ACTIONABLE',
                    :actor,
                    :at,
                    CAST(:before AS jsonb),
                    CAST(:after AS jsonb),
                    :ip
                )
            """),
            {
                "rid": receipt_id,
                "actor": str(user.id),
                "at": now,
                "before": json.dumps({
                    "purpose": old_purpose,
                    "record_version": current["record_version"],
                }),
                "after": json.dumps({
                    "purpose": "ACTIONABLE",
                    "record_version": updated["record_version"],
                }),
                "ip": request.client.host if request.client else None,
            },
        )

        db.commit()

        return {
            "message": "DAK converted to Action Required.",
            "receipt": dict(updated),
            "task_created": False,
        }

    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            500, f"Could not convert DAK: {exc}"
        ) from exc
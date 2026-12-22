"""Dispatch API for the existing SmartDMS schema.

Gate: only an APPROVED draft's CURRENT version can be dispatched, and only with
an existing issued asset (the signed/scanned final document uploaded via
Documents). issued_asset_id is NOT NULL in the real schema, so this is enforced,
never fabricated.

Dispatch numbers are configuration-driven (DISPATCH_NUMBER_PREFIX). Every
dispatch is transactional, prevents duplicate issue of the same version, and is
audited to workflow_events. Guarded to smartdms_rebuild.
"""

import json
import os
import re
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import get_db
from app.current_user import get_current_user
from app.database_safety import require_configured_database

router = APIRouter(prefix="/api/dispatch", tags=["Dispatch"])

EXPECTED_DATABASE = "smartdms_rebuild"


class DispatchRecipient(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    recipient_name_snapshot: str = Field(min_length=1, max_length=250)
    recipient_address_snapshot: str | None = None
    delivery_mode: str = Field(min_length=1, max_length=100)
    tracking_number: str | None = Field(default=None, max_length=100)


class DispatchCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    draft_id: str
    draft_version_id: str
    issued_asset_id: str
    dispatch_mode: str = Field(min_length=1, max_length=100)
    delivery_mode_id: str | None = None
    delivery_reference: str | None = Field(default=None, max_length=150)
    delivery_remarks: str | None = None
    recipients: list[DispatchRecipient] = Field(default_factory=list)



class DispatchRegisterUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    communication_number: str | None = Field(default=None, max_length=150)
    communication_date: str | None = None
    received_mode: str | None = Field(default=None, max_length=100)
    received_date: str | None = None
    assigned_to_user_id: str | None = None
    disposed_by_user_id: str | None = None
    disposed_date: str | None = None
    reference_no: str | None = Field(default=None, max_length=250)
    previous_reference_no: str | None = Field(default=None, max_length=250)
    remarks: str | None = None


def _guard_database(db: Session) -> None:
    require_configured_database(db, "dispatch operation")


def _require_permission(db: Session, user: Any, permission: str) -> None:
    legacy_role = db.execute(
        text("SELECT role FROM public.users WHERE id=:uid"),
        {"uid": user.id},
    ).scalar()
    if str(legacy_role or "").strip().lower() in {"admin", "system_admin", "super_admin"}:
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
        raise HTTPException(status_code=403, detail=f"Missing permission: {permission}")


def _audit(
    db: Session, dispatch_id: str, event_type: str, user_id: str, after: dict
) -> None:
    payload = dict(after)
    payload["_actor_user_id"] = user_id
    db.execute(
        text("""
        INSERT INTO public.workflow_events
        (target_type, target_id, event_type, event_at, after_data)
        VALUES ('dispatch', :tid, :event, :at, CAST(:after AS jsonb))
    """),
        {
            "tid": dispatch_id,
            "event": event_type,
            "at": datetime.now(UTC),
            "after": json.dumps(payload, default=str),
        },
    )


@router.get("/lookups")
def dispatch_lookups(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "dispatch.read")

    drafts = (
        db.execute(
            text("""
        SELECT d.id::text AS id, d.draft_number, d.draft_title, d.draft_status,
               d.current_version_id::text AS current_version_id
        FROM public.drafts d
        JOIN public.draft_dispatch_register rr ON rr.draft_id::text=d.id::text AND rr.is_deleted=false
        WHERE d.draft_status = 'APPROVED'
        ORDER BY d.updated_at DESC
        LIMIT 200
    """)
        )
        .mappings()
        .all()
    )

    modes = (
        db.execute(
            text("""
        SELECT id::text AS id, mode_name
        FROM public.dispatch_modes WHERE is_active = true ORDER BY mode_name
    """)
        )
        .mappings()
        .all()
    )

    assets = (
        db.execute(
            text("""
        SELECT id::text AS id, original_filename AS title
        FROM public.document_assets
        ORDER BY id::text DESC
        LIMIT 200
    """)
        )
        .mappings()
        .all()
    )

    users = db.execute(text("""
        SELECT id::text AS id, display_name
        FROM public.users WHERE is_active=true ORDER BY display_name
    """)).mappings().all()
    return {
        "approved_drafts": [dict(r) for r in drafts],
        "dispatch_modes": [dict(r) for r in modes],
        "assets": [dict(r) for r in assets],
        "users": [dict(r) for r in users],
    }


@router.get("")
def list_dispatches(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    q: str | None = None,
    limit: int = Query(100, ge=1, le=500),
):
    _guard_database(db)
    _require_permission(db, user, "dispatch.read")
    rows = (
        db.execute(
            text("""
        SELECT dp.id, dp.dispatch_number, dp.dispatch_mode, dp.dispatch_status,
               dp.dispatched_at, dp.delivery_reference, dp.delivery_status,
               dp.communication_number, dp.communication_date, dp.received_mode, dp.received_date,
               dp.assigned_to_user_id, dp.disposed_by_user_id, dp.disposed_date,
               dp.previous_reference_no, dp.delivery_remarks AS remarks,
               d.draft_number, d.draft_title, d.subject,
               au.display_name AS assigned_to_name, du.display_name AS disposed_by_name,
               ct.type_name AS communication_type_name,
               f.file_number, f.file_title,
               r.diary_number, r.diary_received_date,
               (SELECT COUNT(*) FROM public.dispatch_recipients dr WHERE dr.dispatch_id = dp.id) AS recipient_count
        FROM public.dispatches dp
        LEFT JOIN public.drafts d ON d.id::text = dp.draft_id
        LEFT JOIN public.communication_types ct ON ct.id::text = d.communication_type_id
        LEFT JOIN public.office_files f ON f.id::text = d.office_file_id
        LEFT JOIN public.document_receipts r ON r.id::text = d.source_receipt_id
        WHERE dp.is_deleted = false
          AND (CAST(:q AS text) IS NULL OR CAST(:q AS text) = ''
               OR dp.dispatch_number ILIKE :pattern OR d.draft_number ILIKE :pattern
               OR d.subject ILIKE :pattern OR f.file_number ILIKE :pattern OR f.file_title ILIKE :pattern)
        ORDER BY dp.dispatched_at DESC
        LIMIT :limit
    """),
            {"q": q, "pattern": f"%{q}%" if q else None, "limit": limit},
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows], "count": len(rows)}



@router.patch("/{dispatch_id}/register")
def update_dispatch_register(
    dispatch_id: str,
    payload: DispatchRegisterUpdate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "dispatch.update")
    current = db.execute(
        text("SELECT * FROM public.dispatches WHERE id::text=:id AND is_deleted=false FOR UPDATE"),
        {"id": dispatch_id},
    ).mappings().first()
    if not current:
        raise HTTPException(status_code=404, detail="Dispatch register entry not found.")
    values = payload.model_dump()
    for key, value in values.items():
        if isinstance(value, str) and not value.strip():
            values[key] = None
    db.execute(text("""
        UPDATE public.dispatches SET
            communication_number=:communication_number,
            communication_date=CAST(:communication_date AS date),
            received_mode=:received_mode,
            received_date=CAST(:received_date AS date),
            assigned_to_user_id=:assigned_to_user_id,
            disposed_by_user_id=:disposed_by_user_id,
            disposed_date=CAST(:disposed_date AS date),
            previous_reference_no=:previous_reference_no,
            delivery_remarks=:remarks
        WHERE id::text=:id
    """), {**values, "id": dispatch_id})
    _audit(db, dispatch_id, "DISPATCH_REGISTER_UPDATED", str(user.id),
           {"before": dict(current), "after": values})
    db.commit()
    return {"id": dispatch_id, "updated": True}


@router.delete("/{dispatch_id}")
def delete_dispatch_register_entry(
    dispatch_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "dispatch.delete")
    current = db.execute(
        text("SELECT id, dispatch_number, dispatch_status FROM public.dispatches WHERE id::text=:id AND is_deleted=false FOR UPDATE"),
        {"id": dispatch_id},
    ).mappings().first()
    if not current:
        raise HTTPException(status_code=404, detail="Dispatch register entry not found.")
    now = datetime.now(UTC)
    db.execute(text("""
        UPDATE public.dispatches SET is_deleted=true, deleted_at=:at, deleted_by_user_id=:uid
        WHERE id::text=:id
    """), {"at": now, "uid": str(user.id), "id": dispatch_id})
    _audit(db, dispatch_id, "DISPATCH_REGISTER_ENTRY_DELETED", str(user.id),
           {"dispatch_number": current["dispatch_number"], "deletion": "soft"})
    db.commit()
    return {"id": dispatch_id, "deleted": True}



@router.get("/register")
def list_correspondence_register(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    q: str | None = None,
    limit: int = Query(100, ge=1, le=500),
):
    _guard_database(db)
    _require_permission(db, user, "dispatch.read")
    rows = db.execute(text("""
        SELECT rr.id, rr.dispatch_id, COALESCE(dp.dispatch_number, rr.communication_number) AS dispatch_number,
               COALESCE(dp.dispatch_status, 'READY_FOR_DISPATCH') AS dispatch_status,
               dp.dispatched_at, dp.dispatch_mode, dp.delivery_status,
               rr.communication_number, rr.communication_date, rr.received_mode,
               rr.received_date, rr.subject_snapshot AS subject, rr.assigned_to_user_id,
               au.display_name AS assigned_to_name, rr.disposed_by_user_id,
               du.display_name AS disposed_by_name, rr.file_name_snapshot, f.file_title,
               rr.disposed_date, rr.remarks, rr.reference_no AS delivery_reference,
               rr.previous_reference_no, d.draft_number, d.draft_title,
               ct.type_name AS communication_type_name,
               dp.dispatch_mode, dp.dispatched_at, dp.delivery_status,
               f.file_number,
               (SELECT COUNT(*) FROM public.dispatch_recipients dr WHERE dr.dispatch_id=dp.id) AS recipient_count
        FROM public.draft_dispatch_register rr
        JOIN public.drafts d ON d.id::text=rr.draft_id::text
        LEFT JOIN public.communication_types ct ON ct.id::text=d.communication_type_id::text
        LEFT JOIN public.office_files f ON f.id::text=d.office_file_id::text
        LEFT JOIN public.users au ON au.id::text=rr.assigned_to_user_id::text
        LEFT JOIN public.users du ON du.id::text=rr.disposed_by_user_id::text
        LEFT JOIN LATERAL (
            SELECT x.* FROM public.dispatches x
            WHERE x.draft_id::text=rr.draft_id::text AND x.is_deleted=false
            ORDER BY x.dispatched_at DESC LIMIT 1
        ) dp ON true
        WHERE rr.is_deleted=false
          AND (CAST(:q AS text) IS NULL OR CAST(:q AS text)=''
               OR rr.communication_number ILIKE :pattern OR d.draft_number ILIKE :pattern
               OR rr.subject_snapshot ILIKE :pattern OR f.file_number ILIKE :pattern
               OR f.file_title ILIKE :pattern)
        ORDER BY rr.communication_date DESC, rr.created_at DESC
        LIMIT :limit
    """), {"q": q, "pattern": f"%{q}%" if q else None, "limit": limit}).mappings().all()
    return {"items": [dict(row) for row in rows], "count": len(rows)}



@router.patch("/register/{register_id}")
def update_correspondence_register(
    register_id: str,
    payload: DispatchRegisterUpdate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "dispatch.update")
    current = db.execute(text("""
        SELECT * FROM public.draft_dispatch_register
        WHERE id::text=:id AND is_deleted=false FOR UPDATE
    """), {"id": register_id}).mappings().first()
    if not current:
        raise HTTPException(status_code=404, detail="Correspondence register entry not found.")
    values = payload.model_dump()
    for key, value in values.items():
        if isinstance(value, str) and not value.strip():
            values[key] = None
    db.execute(text("""
        UPDATE public.draft_dispatch_register SET
            communication_number=COALESCE(:communication_number, communication_number),
            communication_date=COALESCE(CAST(:communication_date AS date), communication_date),
            received_mode=:received_mode, received_date=CAST(:received_date AS date),
            assigned_to_user_id=:assigned_to_user_id, disposed_by_user_id=:disposed_by_user_id,
            disposed_date=CAST(:disposed_date AS date), reference_no=:reference_no,
            previous_reference_no=:previous_reference_no, remarks=:remarks, updated_at=:at
        WHERE id::text=:id
    """), {**values, "at": datetime.now(UTC), "id": register_id})
    _audit(db, register_id, "CORRESPONDENCE_REGISTER_UPDATED", str(user.id),
           {"before": dict(current), "after": values})
    db.commit()
    return {"id": register_id, "updated": True}


@router.delete("/register/{register_id}")
def delete_correspondence_register(
    register_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "dispatch.delete")
    current = db.execute(text("""
        SELECT id, communication_number, draft_id, dispatch_id
        FROM public.draft_dispatch_register
        WHERE id::text=:id AND is_deleted=false FOR UPDATE
    """), {"id": register_id}).mappings().first()
    if not current:
        raise HTTPException(status_code=404, detail="Correspondence register entry not found.")
    if current["dispatch_id"]:
        raise HTTPException(status_code=409, detail="A dispatched correspondence cannot be deleted from the register.")
    now = datetime.now(UTC)
    db.execute(text("""
        UPDATE public.draft_dispatch_register SET is_deleted=true, deleted_at=:at,
            deleted_by_user_id=:uid, updated_at=:at WHERE id::text=:id
    """), {"at": now, "uid": str(user.id), "id": register_id})
    _audit(db, register_id, "CORRESPONDENCE_REGISTER_DELETED", str(user.id),
           {"communication_number": current["communication_number"], "draft_id": current["draft_id"], "deletion": "soft"})
    db.commit()
    return {"id": register_id, "deleted": True}


@router.get("/{dispatch_id}")
def get_dispatch(
    dispatch_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "dispatch.read")
    row = (
        db.execute(
            text("SELECT * FROM public.dispatches WHERE id::text=:id"),
            {"id": dispatch_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Dispatch not found")
    recipients = (
        db.execute(
            text("""
        SELECT id, recipient_name_snapshot, recipient_address_snapshot, delivery_mode,
               tracking_number, delivery_status, delivered_at
        FROM public.dispatch_recipients WHERE dispatch_id::text=:did
        ORDER BY recipient_name_snapshot
    """),
            {"did": dispatch_id},
        )
        .mappings()
        .all()
    )
    return {"dispatch": dict(row), "recipients": [dict(r) for r in recipients]}


@router.post("", status_code=201)
def create_dispatch(
    payload: DispatchCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "dispatch.create")

    prefix = os.getenv("DISPATCH_NUMBER_PREFIX", "").strip()
    if not prefix:
        raise HTTPException(
            status_code=503,
            detail="Dispatch numbering is not configured. Set DISPATCH_NUMBER_PREFIX after the office approves the format.",
        )

    draft = (
        db.execute(
            text("SELECT * FROM public.drafts WHERE id::text=:id"),
            {"id": payload.draft_id},
        )
        .mappings()
        .first()
    )
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found")
    if draft["draft_status"] != "APPROVED":
        raise HTTPException(
            status_code=409,
            detail=f"Only an APPROVED draft can be dispatched. This draft is {draft['draft_status']}. Complete the approval route first.",
        )
    if str(draft["current_version_id"]) != payload.draft_version_id:
        raise HTTPException(
            status_code=409,
            detail="The selected version is not the draft's current approved version.",
        )

    version = db.execute(
        text(
            "SELECT id FROM public.draft_versions WHERE id::text=:vid AND draft_id::text=:did"
        ),
        {"vid": payload.draft_version_id, "did": payload.draft_id},
    ).scalar()
    if not version:
        raise HTTPException(
            status_code=422,
            detail="That version does not belong to the selected draft.",
        )

    asset = db.execute(
        text("SELECT id FROM public.document_assets WHERE id::text=:aid"),
        {"aid": payload.issued_asset_id},
    ).scalar()
    if not asset:
        raise HTTPException(
            status_code=422,
            detail="Issued asset not found. Upload the signed/scanned final document in Documents first, then select it here.",
        )

    mode = db.execute(
        text(
            "SELECT mode_name FROM public.dispatch_modes WHERE mode_name=:m AND is_active=true"
        ),
        {"m": payload.dispatch_mode},
    ).scalar()
    if not mode:
        raise HTTPException(
            status_code=422,
            detail="Unknown dispatch mode. Add it under Master Data â†’ Dispatch Modes first.",
        )

    now = datetime.now(UTC)
    communication_type = db.execute(text("""
        SELECT ct.type_name, ct.code
        FROM public.communication_types ct
        WHERE ct.id::text=:id
    """), {"id": draft["communication_type_id"]}).mappings().first() if draft.get("communication_type_id") else None
    communication_label = (communication_type.get("code") or communication_type.get("type_name") or "CORR") if communication_type else "CORR"
    communication_prefix = re.sub(r"[^A-Z0-9]+", "-", str(communication_label).upper()).strip("-") or "CORR"
    receipt_info = db.execute(text("""
        SELECT dr.diary_received_date, dr.created_for_user_id, dr.letter_reference_number,
               dm.mode_name AS received_mode
        FROM public.document_receipts dr
        LEFT JOIN public.delivery_modes dm ON dm.id::text=dr.delivery_mode_id::text
        WHERE dr.id::text=:rid
    """), {"rid": draft["source_receipt_id"]}).mappings().first() if draft.get("source_receipt_id") else None
    try:
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:k))"),
            {"k": f"smartdms-communication:{communication_prefix}:{now.year}"},
        )
        last_communication = db.execute(
            text("""
                SELECT MAX(split_part(communication_number, '/', 3)::bigint)
                FROM public.dispatches
                WHERE communication_number LIKE :pattern
            """),
            {"pattern": f"{communication_prefix}/{now.year}/%"},
        ).scalar()
        communication_number = f"{communication_prefix}/{now.year}/{int(last_communication or 0) + 1:06d}"

        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:k))"),
            {"k": f"smartdms-dispatch:{prefix}:{now.year}"},
        )

        already = db.execute(
            text(
                "SELECT 1 FROM public.dispatches WHERE draft_id::text=:did AND draft_version_id::text=:vid LIMIT 1"
            ),
            {"did": payload.draft_id, "vid": payload.draft_version_id},
        ).scalar()
        if already:
            raise HTTPException(
                status_code=409,
                detail="This draft version has already been dispatched. No duplicate dispatch was created.",
            )

        last = db.execute(
            text("""
            SELECT MAX(NULLIF(regexp_replace(dispatch_number, '^.*/([0-9]+)$', '\\1'), dispatch_number)::bigint)
            FROM public.dispatches WHERE dispatch_number LIKE :pattern
        """),
            {"pattern": f"{prefix}/{now.year}/%"},
        ).scalar()
        number = f"{prefix}/{now.year}/{int(last or 0) + 1:06d}"

        row = (
            db.execute(
                text("""
            INSERT INTO public.dispatches
            (dispatch_number, draft_id, draft_version_id, issued_asset_id, dispatch_mode,
             dispatched_by_user_id, dispatched_at, delivery_mode_id, dispatch_status,
             delivery_reference, delivery_status, delivery_remarks, created_at,
             communication_number, communication_date, received_mode, received_date,
             assigned_to_user_id, disposed_by_user_id, disposed_date, previous_reference_no)
            VALUES (:number, :did, :vid, :asset, :mode,
                    :uid, :at, :dmid, 'DISPATCHED',
                    :ref, 'PENDING', :remarks, :at,
                    :communication_number, :communication_date, :received_mode, :received_date,
                    :assigned_to_user_id, :disposed_by_user_id, :disposed_date, :previous_reference_no)
            RETURNING id, dispatch_number, dispatch_mode, dispatch_status, dispatched_at, communication_number
        """),
                {
                    "number": number,
                    "did": payload.draft_id,
                    "vid": payload.draft_version_id,
                    "asset": payload.issued_asset_id,
                    "mode": payload.dispatch_mode,
                    "uid": str(user.id),
                    "at": now,
                    "dmid": payload.delivery_mode_id,
                    "ref": payload.delivery_reference,
                    "remarks": payload.delivery_remarks,
                    "communication_number": communication_number,
                    "communication_date": now.date(),
                    "received_mode": receipt_info["received_mode"] if receipt_info else None,
                    "received_date": receipt_info["diary_received_date"] if receipt_info else None,
                    "assigned_to_user_id": receipt_info["created_for_user_id"] if receipt_info else None,
                    "disposed_by_user_id": str(user.id),
                    "disposed_date": now.date(),
                    "previous_reference_no": (receipt_info["letter_reference_number"] if receipt_info else draft.get("reference_number")),
                },
            )
            .mappings()
            .one()
        )
        dispatch_id = str(row["id"])
        db.execute(text("""
            UPDATE public.draft_dispatch_register
            SET dispatch_id=:dispatch_id, disposed_by_user_id=:uid,
                disposed_date=:disposed_date, updated_at=:at
            WHERE draft_id::text=:did AND is_deleted=false
        """), {
            "dispatch_id": dispatch_id, "uid": str(user.id),
            "disposed_date": now.date(), "at": now, "did": payload.draft_id,
        })

        for r in payload.recipients:
            db.execute(
                text("""
                INSERT INTO public.dispatch_recipients
                (dispatch_id, recipient_name_snapshot, recipient_address_snapshot,
                 delivery_mode, tracking_number, delivery_status)
                VALUES (:did, :name, :addr, :mode, :tracking, 'PENDING')
            """),
                {
                    "did": dispatch_id,
                    "name": r.recipient_name_snapshot,
                    "addr": r.recipient_address_snapshot,
                    "mode": r.delivery_mode,
                    "tracking": r.tracking_number,
                },
            )

        db.execute(
            text("UPDATE public.drafts SET draft_status='DISPATCHED', updated_at=:at WHERE id::text=:did"),
            {"did": payload.draft_id, "at": now},
        )
        _audit(db, dispatch_id, "DRAFT_DISPATCHED", str(user.id), dict(row))
        db.commit()
        return {**dict(row), "recipient_count": len(payload.recipients)}
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Dispatch rejected: a duplicate or invalid reference exists.",
        )
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=422,
            detail="Dispatch could not be saved. No partial dispatch was committed.",
        )

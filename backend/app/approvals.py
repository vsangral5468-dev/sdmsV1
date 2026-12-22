"""Draft approval API for the existing SmartDMS schema.

Approval routes live in the FLAT approval_routes table: one row per step, steps
grouped by route_name and ordered by step_number. Submitting a draft matches a
route by draft_nature and creates draft_approvals rows in step order. Approving
every step moves the draft to APPROVED; any rejection moves it to REJECTED.

Safety: guarded to smartdms_rebuild. Steps are decided strictly in sequence and
every decision is audited. This module never invents routes, posts or approvers.
"""

import json
import re
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import get_db
from app.current_user import get_current_user
from app.database_safety import require_configured_database

router = APIRouter(prefix="/api/approvals", tags=["Draft Approvals"])

EXPECTED_DATABASE = "smartdms_rebuild"


class RouteStep(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    approver_post_id: str
    required_action: str = Field(default="APPROVE", max_length=50)
    is_mandatory: bool = True


class RouteCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    route_name: str = Field(min_length=1, max_length=200)
    draft_nature: str | None = Field(default=None, max_length=100)
    category_id: str | None = None
    unit_id: str | None = None
    steps: list[RouteStep] = Field(min_length=1)


class ApprovalDecision(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    decision: str = Field(min_length=1, max_length=20)
    decision_remarks: str | None = None


def _guard_database(db: Session) -> None:
    require_configured_database(db, "approval operation")


def _is_admin_user(db: Session, user: Any) -> bool:
    role = db.execute(
        text("SELECT role FROM public.users WHERE id=:uid"),
        {"uid": user.id},
    ).scalar()
    if str(role or "").strip().lower() in {"admin", "system_admin", "super_admin"}:
        return True
    rbac_admin = db.execute(text("""
        SELECT 1
        FROM public.user_roles ur
        JOIN public.app_roles r ON r.id=ur.role_id AND r.is_active=true
        WHERE ur.user_id=CAST(:uid AS uuid)
          AND upper(r.role_code) IN ('ADMIN', 'SYSTEM_ADMIN', 'SUPER_ADMIN')
        LIMIT 1
    """), {"uid": str(user.id)}).scalar()
    return bool(rbac_admin)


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
        raise HTTPException(status_code=403, detail=f"Missing permission: {permission}")


def _audit(
    db: Session, draft_id: str, event_type: str, user_id: str, after: dict
) -> None:
    payload = dict(after)
    payload["_actor_user_id"] = user_id
    db.execute(
        text("""
        INSERT INTO public.workflow_events
        (target_type, target_id, event_type, event_at, after_data)
        VALUES ('draft', :tid, :event, :at, CAST(:after AS jsonb))
    """),
        {
            "tid": draft_id,
            "event": event_type,
            "at": datetime.now(UTC),
            "after": json.dumps(payload, default=str),
        },
    )



def _ensure_dispatch_register(db: Session, draft_id: str) -> None:
    existing = db.execute(text("""
        SELECT 1 FROM public.draft_dispatch_register
        WHERE draft_id=:did
    """), {"did": draft_id}).scalar()
    if existing:
        return
    info = db.execute(text("""
        SELECT d.id, d.subject, d.reference_number, d.communication_type_id,
               f.file_number, f.file_title, f.previous_reference,
               r.diary_received_date, COALESCE(r.created_for_user_id::text, wt.assigned_to_user_id::text) AS assigned_to_user_id,
               r.letter_reference_number, dm.mode_name AS received_mode,
               ct.type_name, ct.code
        FROM public.drafts d
        LEFT JOIN public.office_files f ON f.id::text=d.office_file_id::text
        LEFT JOIN public.document_receipts r ON r.id::text=d.source_receipt_id::text
        LEFT JOIN public.delivery_modes dm ON dm.id::text=r.delivery_mode_id::text
        LEFT JOIN public.work_tasks wt ON wt.id::text=d.linked_work_task_id::text
        LEFT JOIN public.communication_types ct ON ct.id::text=d.communication_type_id::text
        WHERE d.id::text=:did
    """), {"did": draft_id}).mappings().first()
    if not info:
        raise HTTPException(status_code=404, detail="Draft not found for dispatch register.")
    now = datetime.now(UTC)
    label = info["code"] or info["type_name"] or "CORR"
    prefix = re.sub(r"[^A-Z0-9]+", "-", str(label).upper()).strip("-") or "CORR"
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"),
               {"k": f"smartdms-communication:{prefix}:{now.year}"})
    last = db.execute(text("""
        SELECT MAX(split_part(communication_number, '/', 3)::bigint)
        FROM public.draft_dispatch_register
        WHERE communication_number LIKE :pattern
    """), {"pattern": f"{prefix}/{now.year}/%"}).scalar()
    number = f"{prefix}/{now.year}/{int(last or 0) + 1:06d}"
    file_name = " — ".join(x for x in (info["file_number"], info["file_title"]) if x)
    db.execute(text("""
        INSERT INTO public.draft_dispatch_register
        (draft_id, communication_number, communication_date, received_mode,
         received_date, subject_snapshot, assigned_to_user_id, file_name_snapshot,
         reference_no, previous_reference_no, created_at, updated_at)
        VALUES (:did, :number, :date, :received_mode, :received_date, :subject,
                :assigned, :file_name, :reference, :previous_reference, :at, :at)
        ON CONFLICT (draft_id) DO NOTHING
    """), {
        "did": draft_id, "number": number, "date": None,
        "received_mode": info["received_mode"], "received_date": info["diary_received_date"],
        "subject": info["subject"], "assigned": info["assigned_to_user_id"],
        "file_name": file_name or None,
        "reference": info["letter_reference_number"] or info["reference_number"],
        "previous_reference": info["previous_reference"], "at": now,
    })


def _user_post_ids(db: Session, user_id: Any) -> list[str]:
    rows = (
        db.execute(
            text("""
        SELECT post_id::text AS pid FROM public.user_post_assignments
        WHERE user_id=CAST(:uid AS uuid) AND valid_to IS NULL
    """),
            {"uid": str(user_id)},
        )
        .scalars()
        .all()
    )
    return list(rows)


# ---------- Routes ----------
@router.get("/routes")
def list_routes(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "drafts.read")
    rows = (
        db.execute(
            text("""
        SELECT route_name, draft_nature, category_id, unit_id,
               COUNT(*) AS step_count
        FROM public.approval_routes
        GROUP BY route_name, draft_nature, category_id, unit_id
        ORDER BY route_name
    """)
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.get("/routes/{route_name}/steps")
def get_route_steps(
    route_name: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "drafts.read")
    rows = (
        db.execute(
            text("""
        SELECT ar.step_number, ar.approver_post_id, ar.required_action, ar.is_mandatory,
               p.post_name AS approver_post_name
        FROM public.approval_routes ar
        LEFT JOIN public.organization_posts p ON p.id::text = ar.approver_post_id
        WHERE ar.route_name = :rn
        ORDER BY ar.step_number
    """),
            {"rn": route_name},
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.post("/routes", status_code=201)
def create_route(
    payload: RouteCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "drafts.approve")
    exists = db.execute(
        text("SELECT 1 FROM public.approval_routes WHERE route_name=:rn LIMIT 1"),
        {"rn": payload.route_name},
    ).scalar()
    if exists:
        raise HTTPException(
            status_code=409,
            detail=f"Route '{payload.route_name}' already exists. Choose a different name.",
        )

    for i, step in enumerate(payload.steps):
        post = db.execute(
            text(
                "SELECT 1 FROM public.organization_posts WHERE id::text=:pid AND is_active=true"
            ),
            {"pid": step.approver_post_id},
        ).scalar()
        if not post:
            raise HTTPException(
                status_code=422,
                detail=f"Step {i + 1}: approver post not found or inactive. Create the post under Organization first.",
            )

    try:
        for i, step in enumerate(payload.steps):
            db.execute(
                text("""
                INSERT INTO public.approval_routes
                (route_name, unit_id, draft_nature, category_id,
                 step_number, approver_post_id, required_action, is_mandatory)
                VALUES (:rn, :unit, :nature, :cat, :step, :post, :action, :mand)
            """),
                {
                    "rn": payload.route_name,
                    "unit": payload.unit_id,
                    "nature": payload.draft_nature,
                    "cat": payload.category_id,
                    "step": i + 1,
                    "post": step.approver_post_id,
                    "action": step.required_action,
                    "mand": step.is_mandatory,
                },
            )
        db.commit()
        return {
            "status": "created",
            "route_name": payload.route_name,
            "steps": len(payload.steps),
        }
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=422, detail="Route rejected by a database constraint."
        )
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(status_code=422, detail="Route could not be created.")


# ---------- Submit a draft for approval ----------
@router.post("/drafts/{draft_id}/submit")
def submit_draft(
    draft_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "drafts.create")
    draft = db.execute(
        text("SELECT * FROM public.drafts WHERE id::text=:id FOR UPDATE"),
        {"id": draft_id},
    ).mappings().first()
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found")
    if draft["draft_status"] not in ("DRAFT", "WORKING", "REJECTED"):
        raise HTTPException(status_code=409, detail=f"Draft in {draft['draft_status']} status cannot be submitted.")
    if not draft.get("current_version_id"):
        raise HTTPException(status_code=409, detail="Draft content version is missing.")

    pending_exists = db.execute(text("""
        SELECT 1 FROM public.draft_approvals
        WHERE draft_id=:did AND approval_status='PENDING' LIMIT 1
    """), {"did": draft_id}).scalar()
    if pending_exists:
        raise HTTPException(status_code=409, detail="Draft is already awaiting Admin approval.")

    now = datetime.now(UTC)
    try:
        if draft["approval_required"]:
            next_sequence = db.execute(text("""
                SELECT COALESCE(MAX(approval_sequence), 0) + 1
                FROM public.draft_approvals WHERE draft_id=:did
            """), {"did": draft_id}).scalar()
            db.execute(text("""
                INSERT INTO public.draft_approvals
                (draft_id, draft_version_id, approver_user_id, approver_post_id,
                 approval_sequence, approval_status, assigned_at)
                VALUES (:did, :vid, NULL, NULL, :sequence, 'PENDING', :at)
            """), {"did": draft_id, "vid": draft["current_version_id"],
                   "sequence": int(next_sequence or 1), "at": now})
            status = "PENDING_APPROVAL"
        else:
            status = "APPROVED"
            db.execute(text("""
                UPDATE public.draft_versions
                SET version_status='APPROVED', approved_at=:at, is_immutable=true
                WHERE id::text=:vid AND draft_id::text=:did
            """), {"at": now, "vid": draft["current_version_id"], "did": draft_id})
        db.execute(text("""
            UPDATE public.drafts SET draft_status=:status, updated_at=:at
            WHERE id::text=:did
        """), {"status": status, "at": now, "did": draft_id})
        if status == "APPROVED":
            _ensure_dispatch_register(db, draft_id)
        _audit(db, draft_id, "DRAFT_SUBMITTED", str(user.id), {
            "draft_status": status,
            "approval_mode": "SINGLE_ADMIN" if draft["approval_required"] else "NOT_REQUIRED",
        })
        db.commit()
        return {"status": status, "route": "Admin approval" if draft["approval_required"] else "Approval not required",
                "steps": 1 if draft["approval_required"] else 0}
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(status_code=422, detail="Draft could not be submitted.")


@router.get("/drafts/{draft_id}")
def list_draft_approvals(
    draft_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "drafts.read")
    rows = (
        db.execute(
            text("""
        SELECT da.id, da.draft_id, da.approver_post_id, da.approval_sequence,
               da.approval_status, da.decision_remarks, da.assigned_at, da.decided_at,
               da.approver_user_id,
               p.post_name AS approver_post_name,
               u.display_name AS approver_user_name
        FROM public.draft_approvals da
        LEFT JOIN public.organization_posts p ON p.id::text = da.approver_post_id
        LEFT JOIN public.users u ON u.id::text = da.approver_user_id
        WHERE da.draft_id=:did
        ORDER BY da.approval_sequence
    """),
            {"did": draft_id},
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows], "count": len(rows)}


# ---------- Approver's pending queue ----------
@router.get("/pending")
def list_pending(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "drafts.read")
    if not _is_admin_user(db, user):
        return {"items": [], "count": 0, "note": "Draft approvals are handled by the Admin queue."}
    rows = db.execute(text("""
        SELECT da.id, da.draft_id, da.approval_sequence, da.assigned_at,
               d.draft_number, d.draft_title, d.draft_nature, d.draft_status,
               NULL::text AS approver_post_name
        FROM public.draft_approvals da
        JOIN public.drafts d ON d.id::text=da.draft_id::text
        WHERE da.approval_status='PENDING'
          AND da.draft_version_id::text=d.current_version_id::text
          AND NOT EXISTS (
              SELECT 1 FROM public.draft_approvals newer
              WHERE newer.draft_id::text=da.draft_id::text
                AND newer.draft_version_id::text=da.draft_version_id::text
                AND newer.approval_status='PENDING'
                AND newer.approval_sequence>da.approval_sequence
          )
        ORDER BY da.assigned_at, d.created_at
    """)).mappings().all()
    return {"items": [dict(row) for row in rows], "count": len(rows)}


@router.post("/{approval_id}/decide")
def decide_approval(
    approval_id: str,
    payload: ApprovalDecision,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "drafts.approve")
    if not _is_admin_user(db, user):
        raise HTTPException(status_code=403, detail="Only an Admin can decide draft approvals.")

    approval = db.execute(
        text("SELECT * FROM public.draft_approvals WHERE id::text=:id FOR UPDATE"),
        {"id": approval_id},
    ).mappings().first()
    if not approval:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    if approval["approval_status"] != "PENDING":
        raise HTTPException(status_code=409, detail="This approval request has already been decided.")

    draft = db.execute(
        text("SELECT * FROM public.drafts WHERE id::text=:id FOR UPDATE"),
        {"id": str(approval["draft_id"])},
    ).mappings().first()
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found.")
    if str(draft["current_version_id"]) != str(approval["draft_version_id"]):
        raise HTTPException(status_code=409, detail="This approval request is not for the current draft version.")

    decision = payload.decision.strip().upper()
    if decision not in {"APPROVED", "RETURNED", "REJECTED"}:
        raise HTTPException(status_code=422, detail="Decision must be APPROVED, RETURNED or REJECTED.")
    if decision in {"RETURNED", "REJECTED"} and not (payload.decision_remarks or "").strip():
        raise HTTPException(status_code=422, detail="A reason is required when returning or rejecting a draft.")

    now = datetime.now(UTC)
    new_status = {"APPROVED": "APPROVED", "RETURNED": "WORKING", "REJECTED": "REJECTED"}[decision]
    try:
        db.execute(text("""
            UPDATE public.draft_approvals
            SET approval_status=:status, approver_user_id=:uid,
                decided_at=:at, decision_remarks=:remarks
            WHERE id::text=:id
        """), {
            "status": decision, "uid": str(user.id), "at": now,
            "remarks": payload.decision_remarks, "id": approval_id,
        })
        db.execute(text("""
            UPDATE public.drafts SET draft_status=:status, updated_at=:at
            WHERE id::text=:did
        """), {"status": new_status, "at": now, "did": str(approval["draft_id"])})
        db.execute(text("""
            UPDATE public.draft_versions
            SET version_status=:version_status, is_immutable=:immutable,
                approved_at=CASE WHEN :approved THEN :at ELSE NULL END
            WHERE id::text=:vid AND draft_id::text=:did
        """), {
            "version_status": "APPROVED" if decision == "APPROVED" else decision,
            "immutable": decision != "RETURNED",
            "approved": decision == "APPROVED",
            "at": now, "vid": str(approval["draft_version_id"]),
            "did": str(approval["draft_id"]),
        })
        if decision == "APPROVED":
            _ensure_dispatch_register(db, str(approval["draft_id"]))
        _audit(db, str(approval["draft_id"]), f"DRAFT_APPROVAL_{decision}", str(user.id), {
            "approval_id": approval_id,
            "draft_version_id": str(approval["draft_version_id"]),
            "draft_status": new_status,
            "remarks": payload.decision_remarks,
        })
        db.commit()
        return {"decision": decision, "draft_status": new_status}
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(status_code=422, detail="Decision could not be recorded.")



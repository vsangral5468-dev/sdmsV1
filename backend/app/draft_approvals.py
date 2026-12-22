"""Draft Approval API for the existing SmartDMS schema.

Safety: every request is guarded to smartdms_rebuild. This module does not create
or alter tables. Approval routes define which posts must approve a draft, in sequence.
Drafts move through approval statuses: PENDING â†’ APPROVED / REJECTED.
"""

import json
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import get_db
from app.current_user import get_current_user
from app.database_safety import require_configured_database

router = APIRouter(prefix="/api/draft-approvals", tags=["Draft Approvals"])

EXPECTED_DATABASE = "smartdms_rebuild"


class ApprovalRouteCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    route_name: str = Field(min_length=1, max_length=200)
    unit_id: str | None = None
    draft_nature: str | None = Field(default=None, max_length=100)
    category_id: str | None = None


class RouteStepCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    approver_post_id: str
    required_action: str = Field(min_length=1, max_length=50)
    is_mandatory: bool = True


class ApprovalDecision(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    decision: str = Field(min_length=1, max_length=20)
    decision_remarks: str | None = None


def _guard_database(db: Session) -> None:
    require_configured_database(db, "draft approval operation")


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


@router.get("/routes")
def list_routes(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    limit: int = Query(100, ge=1, le=500),
):
    _guard_database(db)
    _require_permission(db, user, "drafts.read")
    rows = (
        db.execute(
            text("""
        SELECT id, route_name, unit_id, draft_nature, category_id, is_active
        FROM public.approval_routes
        WHERE is_active=true
        ORDER BY route_name
        LIMIT :limit
    """),
            {"limit": limit},
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.get("/routes/{route_id}/steps")
def list_route_steps(
    route_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "drafts.read")
    rows = (
        db.execute(
            text("""
        SELECT id, route_id, step_number, approver_post_id, required_action, is_mandatory, is_active
        FROM public.approval_routes_steps
        WHERE route_id=:rid AND is_active=true
        ORDER BY step_number
    """),
            {"rid": route_id},
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.post("/routes", status_code=201)
def create_route(
    payload: ApprovalRouteCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "drafts.create")
    try:
        row = (
            db.execute(
                text("""
            INSERT INTO public.approval_routes
            (route_name, unit_id, draft_nature, category_id, is_active)
            VALUES (:name, :unit, :nature, :cat, true)
            RETURNING *
        """),
                {
                    "name": payload.route_name,
                    "unit": payload.unit_id,
                    "nature": payload.draft_nature,
                    "cat": payload.category_id,
                },
            )
            .mappings()
            .one()
        )
        db.commit()
        return dict(row)
    except Exception:
        db.rollback()
        raise HTTPException(status_code=422, detail="Route could not be created.")


@router.post("/routes/{route_id}/steps", status_code=201)
def add_route_step(
    route_id: str,
    payload: RouteStepCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "drafts.create")
    try:
        last = db.execute(
            text(
                "SELECT COALESCE(MAX(step_number),0) FROM public.approval_routes_steps WHERE route_id=:rid"
            ),
            {"rid": route_id},
        ).scalar()
        next_step = int(last) + 1
        row = (
            db.execute(
                text("""
            INSERT INTO public.approval_routes_steps
            (route_id, step_number, approver_post_id, required_action, is_mandatory, is_active)
            VALUES (:rid, :step, :post, :action, :mandatory, true)
            RETURNING *
        """),
                {
                    "rid": route_id,
                    "step": next_step,
                    "post": payload.approver_post_id,
                    "action": payload.required_action,
                    "mandatory": payload.is_mandatory,
                },
            )
            .mappings()
            .one()
        )
        db.commit()
        return dict(row)
    except Exception:
        db.rollback()
        raise HTTPException(status_code=422, detail="Step could not be added.")


@router.get("/draft/{draft_id}/approvals")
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
        SELECT da.id, da.draft_id, da.draft_version_id, da.approver_user_id, da.approver_post_id,
               da.approval_sequence, da.approval_status, da.decision_remarks,
               da.assigned_at, da.decided_at,
               op.post_name AS approver_post_name
        FROM public.draft_approvals da
        LEFT JOIN public.organization_posts op ON op.id=da.approver_post_id
        WHERE da.draft_id=:did
        ORDER BY da.approval_sequence
    """),
            {"did": draft_id},
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.post("/draft/{draft_id}/submit")
def submit_draft_for_approval(
    draft_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "drafts.create")
    draft = (
        db.execute(text("SELECT * FROM public.drafts WHERE id::text=:id FOR UPDATE"), {"id": draft_id})
        .mappings()
        .first()
    )
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found")
    if draft["draft_status"] not in {"DRAFT", "WORKING"}:
        raise HTTPException(status_code=409, detail="Only an editable draft can be submitted.")
    if not draft.get("current_version_id"):
        raise HTTPException(status_code=409, detail="Draft content version is missing.")

    existing = db.execute(text("""
        SELECT 1 FROM public.draft_approvals
        WHERE draft_id=:did AND approval_status='PENDING'
        LIMIT 1
    """), {"did": draft_id}).scalar()
    if existing:
        raise HTTPException(status_code=409, detail="This draft is already awaiting approval.")

    now = datetime.now(UTC)
    try:
        if draft["approval_required"]:
            db.execute(text("""
                INSERT INTO public.draft_approvals
                (draft_id, draft_version_id, approver_user_id, approver_post_id,
                 approval_sequence, approval_status, assigned_at)
                VALUES (:did, :vid, NULL, NULL, 1, 'PENDING', :at)
            """), {"did": draft_id, "vid": draft["current_version_id"], "at": now})
            next_status = "PENDING_APPROVAL"
            event = "DRAFT_SUBMITTED_FOR_ADMIN_APPROVAL"
        else:
            next_status = "APPROVED"
            event = "DRAFT_SUBMITTED_WITHOUT_APPROVAL"
            db.execute(text("""
                UPDATE public.draft_versions
                SET version_status='APPROVED', approved_at=:at, is_immutable=true
                WHERE id::text=:vid AND draft_id::text=:did
            """), {"at": now, "vid": draft["current_version_id"], "did": draft_id})

        db.execute(text("""
            UPDATE public.drafts SET draft_status=:status, updated_at=:at
            WHERE id::text=:did
        """), {"status": next_status, "at": now, "did": draft_id})
        _audit(db, draft_id, event, str(user.id), {
            "draft_status": next_status,
            "approval_required": bool(draft["approval_required"]),
            "approval_mode": "SINGLE_ADMIN" if draft["approval_required"] else "NOT_REQUIRED",
        })
        db.commit()
        return {"status": next_status, "approval_required": bool(draft["approval_required"])}
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(status_code=422, detail="Draft could not be submitted.")


@router.post("/approvals/{approval_id}/decide")
def decide_approval(
    approval_id: str,
    payload: ApprovalDecision,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "drafts.approve")
    approval = (
        db.execute(
            text("SELECT * FROM public.draft_approvals WHERE id=:id"),
            {"id": approval_id},
        )
        .mappings()
        .first()
    )
    if not approval:
        raise HTTPException(status_code=404, detail="Approval step not found")
    if approval["approval_status"] != "PENDING":
        raise HTTPException(
            status_code=409, detail="This approval step has already been decided."
        )

    decision = payload.decision.upper()
    if decision not in ("APPROVED", "RETURNED", "REJECTED"):
        raise HTTPException(
            status_code=422, detail="Decision must be APPROVED, RETURNED or REJECTED."
        )

    now = datetime.now(UTC)
    try:
        db.execute(
            text("""
            UPDATE public.draft_approvals
            SET approval_status=:status, approver_user_id=:uid, decided_at=:at, decision_remarks=:remarks
            WHERE id=:aid
        """),
            {
                "status": decision,
                "uid": str(user.id),
                "at": now,
                "remarks": payload.decision_remarks,
                "aid": approval_id,
            },
        )

        # Check if all mandatory steps are decided
        all_decided = db.execute(
            text("""
            SELECT COUNT(*) FROM public.draft_approvals
            WHERE draft_id=:did AND approval_status='PENDING'
        """),
            {"did": approval["draft_id"]},
        ).scalar()

        if all_decided == 0:
            # All steps decided â€” check if any rejected
            any_rejected = db.execute(
                text("""
                SELECT COUNT(*) FROM public.draft_approvals
                WHERE draft_id=:did AND approval_status='REJECTED'
            """),
                {"did": approval["draft_id"]},
            ).scalar()

            any_returned = db.execute(
                text("""
                SELECT COUNT(*) FROM public.draft_approvals
                WHERE draft_id=:did AND approval_status='RETURNED'
            """),
                {"did": approval["draft_id"]},
            ).scalar()
            final_status = "REJECTED" if any_rejected > 0 else ("WORKING" if any_returned > 0 else "APPROVED")
            db.execute(
                text("UPDATE public.drafts SET draft_status=:status, updated_at=:at WHERE id::text=:did"),
                {"status": final_status, "at": now, "did": approval["draft_id"]},
            )
            db.execute(text("""
                UPDATE public.draft_versions
                SET version_status=:version_status,
                    is_immutable=:immutable,
                    approved_at=CASE WHEN :approved THEN :at ELSE NULL END
                WHERE id::text=:vid
            """), {
                "version_status": "APPROVED" if final_status == "APPROVED" else ("RETURNED" if final_status == "WORKING" else "REJECTED"),
                "immutable": final_status != "WORKING",
                "approved": final_status == "APPROVED",
                "at": now,
                "vid": approval["draft_version_id"],
            })
            _audit(
                db,
                approval["draft_id"],
                f"DRAFT_{final_status}",
                str(user.id),
                {"draft_status": final_status},
            )

        db.commit()
        return {"status": decision, "all_decided": all_decided == 0}
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(status_code=422, detail="Decision could not be recorded.")

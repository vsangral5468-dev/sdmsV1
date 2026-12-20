from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import get_db
from app.current_user import get_current_user

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


@router.get("")
def list_notifications(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=100),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        text("""
            SELECT id, task_id, receipt_id, notification_type, title, body,
                   scheduled_at, created_at, read_at
            FROM public.notifications
            WHERE recipient_user_id = :user_id
              AND (:unread_only = FALSE OR read_at IS NULL)
            ORDER BY created_at DESC, id DESC
            LIMIT :limit
        """),
        {"user_id": user.id, "unread_only": unread_only, "limit": limit},
    ).mappings().all()
    return {"items": [dict(row) for row in rows], "count": len(rows)}


@router.get("/unread-count")
def unread_count(user=Depends(get_current_user), db: Session = Depends(get_db)):
    count = db.execute(
        text("""
            SELECT COUNT(*)::int
            FROM public.notifications
            WHERE recipient_user_id = :user_id AND read_at IS NULL
        """),
        {"user_id": user.id},
    ).scalar_one()
    return {"unread": count}


@router.patch("/{notification_id}/read")
def mark_notification_read(
    notification_id: UUID,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.execute(
        text("""
            UPDATE public.notifications
            SET read_at = COALESCE(read_at, now())
            WHERE id = :id AND recipient_user_id = :user_id
            RETURNING id, read_at
        """),
        {"id": notification_id, "user_id": user.id},
    ).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    db.commit()
    return dict(row)


@router.post("/read-all")
def mark_all_notifications_read(
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = db.execute(
        text("""
            UPDATE public.notifications
            SET read_at = now()
            WHERE recipient_user_id = :user_id AND read_at IS NULL
        """),
        {"user_id": user.id},
    )
    db.commit()
    return {"marked_read": result.rowcount or 0}

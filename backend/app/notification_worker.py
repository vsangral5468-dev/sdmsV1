"""One-shot, restart-safe notification scheduler.

Run this command from the backend directory every 15 minutes using the host
scheduler (Windows Task Scheduler, cron, or a dedicated worker service):
    python -m app.notification_worker --once

The worker is intentionally not started inside FastAPI, so multiple API
workers cannot multiply scheduled jobs. All inserts are idempotent by
notification dedupe_key.
"""
from __future__ import annotations

import argparse
import logging
from logging.handlers import RotatingFileHandler
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import text

from app.database import SessionLocal

IST = ZoneInfo("Asia/Kolkata")
logger = logging.getLogger(__name__)
FINAL_TASK_STATES = ("APPROVED", "CLOSED", "REJECTED")


def _insert_notification(
    db,
    *,
    recipient_user_id,
    task_id=None,
    receipt_id=None,
    notification_type: str,
    title: str,
    body: str,
    dedupe_key: str,
) -> bool:
    inserted = db.execute(
        text("""
            INSERT INTO public.notifications
                (id, recipient_user_id, task_id, receipt_id, notification_type,
                 title, body, dedupe_key, scheduled_at, created_at)
            VALUES
                (gen_random_uuid(), :recipient, :task_id, :receipt_id, :kind,
                 :title, :body, :dedupe_key, now(), now())
            ON CONFLICT (dedupe_key) DO NOTHING
            RETURNING id
        """),
        {
            "recipient": recipient_user_id,
            "task_id": task_id,
            "receipt_id": receipt_id,
            "kind": notification_type,
            "title": title,
            "body": body,
            "dedupe_key": dedupe_key,
        },
    ).scalar_one_or_none()
    return inserted is not None


def _task_reminders(db, now_utc: datetime, today_ist: date) -> int:
    created = 0
    tasks = db.execute(
        text("""
            SELECT id, task_number, title, assigned_to_user_id, due_at, status
            FROM public.work_tasks
            WHERE due_at IS NOT NULL
              AND due_at <= now() + interval '24 hours'
              AND status NOT IN ('APPROVED', 'CLOSED', 'REJECTED')
        """)
    ).mappings().all()
    admins = db.execute(
        text("""
            SELECT u.id FROM public.users u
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
        """)
    ).scalars().all()

    for task in tasks:
        if str(task["status"] or "").upper() in FINAL_TASK_STATES:
            continue
        due_at = task["due_at"]
        if due_at is None:
            continue
        local_due = due_at.astimezone(IST)
        label = f"Task {task['task_number'] or str(task['id'])}"
        if now_utc < due_at <= now_utc + timedelta(hours=24):
            created += _insert_notification(
                db,
                recipient_user_id=task["assigned_to_user_id"],
                task_id=task["id"],
                notification_type="TASK_DUE_SOON",
                title=f"{label} is due within 24 hours",
                body=task["title"],
                dedupe_key=f"task:{task['id']}:due-soon-24h",
            )
        if local_due.date() == today_ist and datetime.now(IST).time() >= time(9, 0):
            created += _insert_notification(
                db,
                recipient_user_id=task["assigned_to_user_id"],
                task_id=task["id"],
                notification_type="TASK_DUE_TODAY",
                title=f"{label} is due today",
                body=task["title"],
                dedupe_key=f"task:{task['id']}:due-today:{today_ist.isoformat()}",
            )
        if due_at < now_utc:
            overdue_body = f"{task['title']} · Due {local_due.strftime('%d %b %Y %H:%M IST')}"
            created += _insert_notification(
                db,
                recipient_user_id=task["assigned_to_user_id"],
                task_id=task["id"],
                notification_type="TASK_OVERDUE",
                title=f"{label} is overdue",
                body=overdue_body,
                dedupe_key=f"task:{task['id']}:overdue:{today_ist.isoformat()}",
            )
            for admin_id in admins:
                created += _insert_notification(
                    db,
                    recipient_user_id=admin_id,
                    task_id=task["id"],
                    notification_type="TASK_OVERDUE_ADMIN",
                    title=f"{label} assigned to an employee is overdue",
                    body=overdue_body,
                    dedupe_key=f"task:{task['id']}:overdue:{today_ist.isoformat()}:admin:{admin_id}",
                )
    return created


def _receipt_reminders(db, today_ist: date) -> int:
    """Notify direct owners, linked task assignees, and active assigned-post users."""
    recipients = db.execute(
        text("""
            WITH receipt_recipients AS (
                SELECT r.id::text AS receipt_id, r.diary_number, r.due_date,
                       r.created_for_user_id::text AS user_id,
                       NULL::uuid AS task_id
                FROM public.document_receipts r
                WHERE r.due_date IS NOT NULL AND r.created_for_user_id IS NOT NULL
                UNION
                SELECT r.id::text, r.diary_number, r.due_date,
                       wt.assigned_to_user_id::text, wt.id
                FROM public.document_receipts r
                JOIN public.work_tasks wt ON wt.receipt_id::text = r.id::text
                WHERE r.due_date IS NOT NULL
                UNION
                SELECT r.id::text, r.diary_number, r.due_date,
                       upa.user_id::text, NULL::uuid
                FROM public.document_receipts r
                JOIN public.user_post_assignments upa
                  ON upa.post_id::text = r.assigned_post_id::text
                 AND upa.valid_to IS NULL
                WHERE r.due_date IS NOT NULL AND r.assigned_post_id IS NOT NULL
            )
            SELECT DISTINCT rr.receipt_id, rr.diary_number, rr.due_date,
                   u.id AS recipient_user_id, rr.task_id
            FROM receipt_recipients rr
            JOIN public.users u ON u.id::text = rr.user_id AND u.is_active = TRUE
            WHERE rr.due_date IN (:tomorrow, :today)
        """),
        {"today": today_ist, "tomorrow": today_ist + timedelta(days=1)},
    ).mappings().all()

    created = 0
    for row in recipients:
        due_date = row["due_date"]
        diary = row["diary_number"] or row["receipt_id"]
        if due_date == today_ist and datetime.now(IST).time() < time(9, 0):
            continue
        if due_date == today_ist:
            kind = "DAK_DUE_TODAY"
            title = f"DAK {diary} is due today"
            key_part = "due-today"
        else:
            kind = "DAK_DUE_SOON"
            title = f"DAK {diary} is due tomorrow"
            key_part = "due-soon"
        created += _insert_notification(
            db,
            recipient_user_id=row["recipient_user_id"],
            task_id=row["task_id"],
            receipt_id=row["receipt_id"],
            notification_type=kind,
            title=title,
            body=f"Due date: {due_date.isoformat()} (IST)",
            dedupe_key=f"dak:{row['receipt_id']}:{row['recipient_user_id']}:{key_part}:{due_date.isoformat()}",
        )
    return created


def run_once() -> dict[str, int]:
    now_utc = datetime.now(IST).astimezone(ZoneInfo("UTC"))
    today_ist = datetime.now(IST).date()
    db = SessionLocal()
    try:
        task_count = _task_reminders(db, now_utc, today_ist)
        dak_count = _receipt_reminders(db, today_ist)
        db.commit()
        return {"task_notifications_created": task_count, "dak_notifications_created": dak_count}
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate SmartDMS in-app reminders once.")
    parser.add_argument("--once", action="store_true", help="Run one reminder pass (default).")
    parser.parse_args()
    log_path = Path(__file__).resolve().parents[1] / "logs" / "notification-worker.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        handlers=[
            RotatingFileHandler(log_path, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )
    try:
        result = run_once()
        logger.info("Notification worker completed: %s", result)
        print(result)
    except Exception:
        logger.exception("Notification worker failed")
        raise


if __name__ == "__main__":
    main()

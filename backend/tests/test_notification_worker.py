from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.notification_worker import _insert_notification, _task_reminders


class FakeResult:
    def __init__(self, value=None, rows=None):
        self.value = value
        self.rows = rows or []

    def scalar_one_or_none(self):
        return self.value

    def mappings(self):
        return self

    def all(self):
        return self.rows

    def scalars(self):
        return self



class FakeSession:
    def __init__(self, rows=None, inserted=True):
        self.rows = rows or []
        self.inserted = inserted
        self.calls = []

    def execute(self, statement, params=None):
        sql = str(statement)
        self.calls.append((sql, params or {}))
        if "SELECT id, task_number, title" in sql:
            return FakeResult(rows=self.rows)
        if "SELECT id FROM public.users" in sql or "SELECT u.id FROM public.users u" in sql:
            return FakeResult(rows=[])
        if "INSERT INTO public.notifications" in sql:
            return FakeResult(value=uuid4() if self.inserted else None)
        raise AssertionError(f"Unexpected SQL: {sql}")


def test_notification_insert_uses_unique_dedupe_key_and_conflict_noop():
    db = FakeSession(inserted=True)
    result = _insert_notification(
        db,
        recipient_user_id=uuid4(),
        task_id=uuid4(),
        notification_type="TASK_DUE_TODAY",
        title="Due today",
        body="Finish the task",
        dedupe_key="task:abc:due-today:2026-12-17",
    )
    assert result is True
    sql, params = db.calls[0]
    assert "ON CONFLICT (dedupe_key) DO NOTHING" in sql
    assert params["dedupe_key"] == "task:abc:due-today:2026-12-17"


def test_notification_insert_reports_duplicate_without_creating_another_row():
    db = FakeSession(inserted=False)
    result = _insert_notification(
        db,
        recipient_user_id=uuid4(),
        task_id=uuid4(),
        notification_type="TASK_DUE_TODAY",
        title="Due today",
        body="Finish the task",
        dedupe_key="task:abc:due-today:2026-12-17",
    )
    assert result is False


def test_task_reminder_schedules_once_per_due_window_and_overdue_local_day():
    now = datetime(2026, 12, 17, 4, 0, tzinfo=UTC)
    due_soon = uuid4()
    overdue = uuid4()
    same_day_overdue = uuid4()
    db = FakeSession(rows=[
        {
            "id": due_soon, "task_number": "100", "title": "Due soon",
            "assigned_to_user_id": uuid4(), "due_at": now + timedelta(hours=12),
            "status": "IN_PROGRESS",
        },
        {
            "id": overdue, "task_number": "101", "title": "Overdue",
            "assigned_to_user_id": uuid4(), "due_at": now - timedelta(days=2),
            "status": "BLOCKED",
        },
        {
            "id": same_day_overdue, "task_number": "103", "title": "Due earlier today",
            "assigned_to_user_id": uuid4(), "due_at": now - timedelta(minutes=10),
            "status": "IN_PROGRESS",
        },
        {
            "id": uuid4(), "task_number": "102", "title": "Closed",
            "assigned_to_user_id": uuid4(), "due_at": now - timedelta(days=2),
            "status": "CLOSED",
        },
    ])
    count = _task_reminders(db, now, datetime(2026, 12, 17).date())
    inserts = [params for sql, params in db.calls if "INSERT INTO public.notifications" in sql]
    assert count >= 2
    assert any(params["dedupe_key"] == f"task:{due_soon}:due-soon-24h" for params in inserts)
    assert any(params["dedupe_key"] == f"task:{overdue}:overdue:2026-12-17" for params in inserts)
    assert any(params["dedupe_key"] == f"task:{same_day_overdue}:overdue:2026-12-17" for params in inserts)
    assert not any("task:102" in params["dedupe_key"] for params in inserts)

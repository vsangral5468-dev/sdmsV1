from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.config import settings
from app.tasks import TaskCreate, _ensure_not_self_review, _ensure_task_writes_enabled


def test_task_requires_office_file_and_issuing_contact():
    with pytest.raises(ValidationError):
        TaskCreate(
            title="Review file",
            instructions="Review and report.",
            assigned_to_user_id=uuid4(),
        )


def test_task_can_be_created_for_office_file_without_registered_dak():
    payload = TaskCreate(
        title="Review file",
        instructions="Review and report.",
        assigned_to_user_id=uuid4(),
        office_file_id="office-file-123",
        task_issued_by_contact_id="contact-456",
        receipt_id=None,
        due_at=datetime(2026, 12, 31, 12, 0, tzinfo=UTC),
    )

    assert payload.office_file_id == "office-file-123"
    assert payload.receipt_id is None
    assert payload.task_issued_by_contact_id == "contact-456"


def test_task_accepts_optional_registered_dak_reference():
    payload = TaskCreate(
        title="Act on DAK",
        instructions="Process the registered DAK.",
        assigned_to_user_id=uuid4(),
        office_file_id="office-file-123",
        task_issued_by_contact_id="internal-contact-789",
        receipt_id="DAK-123",
    )

    assert payload.receipt_id == "DAK-123"



class CurrentDatabaseSession:
    def __init__(self, database_name: str):
        self.database_name = database_name

    def execute(self, statement):
        class Result:
            def scalar_one(inner_self):
                return self.database_name
        return Result()


def test_task_mutations_are_disabled_by_default(monkeypatch):
    monkeypatch.setattr(settings, "task_writes_enabled", False)
    monkeypatch.setattr(settings, "task_writes_database", "smartdms_test_clean")
    with pytest.raises(HTTPException) as exc:
        _ensure_task_writes_enabled(CurrentDatabaseSession("smartdms_test_clean"))
    assert exc.value.status_code == 503


@pytest.mark.parametrize("database_name", ["smartdms_test", "smartdms_rebuild"])
def test_task_mutations_are_blocked_on_protected_databases(monkeypatch, database_name):
    monkeypatch.setattr(settings, "task_writes_enabled", True)
    monkeypatch.setattr(settings, "task_writes_database", "smartdms_test_clean")
    monkeypatch.setattr(settings, "protected_database_names", {"smartdms_test", "smartdms_rebuild"})
    with pytest.raises(HTTPException) as exc:
        _ensure_task_writes_enabled(CurrentDatabaseSession(database_name))
    assert exc.value.status_code == 503


def test_task_mutations_are_allowed_only_on_explicit_clean_test_database(monkeypatch):
    monkeypatch.setattr(settings, "task_writes_enabled", True)
    monkeypatch.setattr(settings, "task_writes_database", "smartdms_test_clean")
    monkeypatch.setattr(settings, "protected_database_names", {"smartdms_test", "smartdms_rebuild"})
    _ensure_task_writes_enabled(CurrentDatabaseSession("smartdms_test_clean"))



def test_admin_assignee_cannot_review_own_task():
    admin_id = uuid4()
    with pytest.raises(HTTPException) as exc:
        _ensure_not_self_review(admin_id, admin_id)
    assert exc.value.status_code == 403
    assert "different authorised Admin" in exc.value.detail


def test_different_admin_can_review_assigned_task():
    _ensure_not_self_review(uuid4(), uuid4())



def test_self_review_guard_compares_uuid_and_string_ids():
    admin_id = uuid4()
    with pytest.raises(HTTPException) as exc:
        _ensure_not_self_review(admin_id, str(admin_id))
    assert exc.value.status_code == 403

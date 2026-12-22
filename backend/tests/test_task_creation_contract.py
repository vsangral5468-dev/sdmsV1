from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.config import settings
from app.tasks import StatusChange, TaskCreate, TaskReassign, _ensure_task_writes_enabled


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



def test_rbac_admin_role_receives_full_task_permissions_without_legacy_role_column():
    from app.tasks import _permissions_for_role

    permissions = _permissions_for_role("employee", has_admin_role=True)

    assert "tasks.read_all" in permissions
    assert "tasks.assign" in permissions
    assert "tasks.review" in permissions
    assert "tasks.close" in permissions


def test_inactive_or_unrecognised_user_role_receives_no_task_permissions():
    from app.tasks import _permissions_for_role

    assert _permissions_for_role(None) == set()
    assert _permissions_for_role("") == set()


def test_regular_employee_receives_only_own_task_permissions():
    from app.tasks import _permissions_for_role

    permissions = _permissions_for_role("employee")

    assert permissions == {
        "tasks.read_own",
        "tasks.update_own",
        "tasks.notes.create",
        "dak.read",
    }
    assert "tasks.review" not in permissions



def test_submit_action_accepts_completion_remarks():
    payload = StatusChange(action="submit", completion_remarks="Completed the review and attached the report.")
    assert payload.completion_remarks == "Completed the review and attached the report."


def test_completion_remarks_are_length_limited():
    with pytest.raises(ValidationError):
        StatusChange(action="submit", completion_remarks="x" * 10001)


def test_task_evidence_requirement_is_opt_in_and_explicit():
    base = {
        "title": "Review file",
        "instructions": "Review and report.",
        "assigned_to_user_id": uuid4(),
        "office_file_id": "office-file-123",
        "task_issued_by_contact_id": "contact-456",
    }
    assert TaskCreate(**base).requires_evidence is False
    assert TaskCreate(**base, requires_evidence=True).requires_evidence is True


def test_submission_attachment_ids_are_typed_as_uuids():
    attachment_id = uuid4()
    payload = StatusChange(
        action="submit",
        completion_remarks="Completed and attached the report.",
        submission_attachment_ids=[attachment_id],
    )
    assert payload.submission_attachment_ids == [attachment_id]


def test_reassignment_requires_a_reason():
    with pytest.raises(ValidationError):
        TaskReassign(assigned_to_user_id=uuid4(), reason="   ")

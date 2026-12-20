from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.tasks import TaskCreate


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

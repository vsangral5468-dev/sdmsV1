import pytest
from fastapi import HTTPException
from types import SimpleNamespace

from app.ingestion import _ensure_task_accepts_upload


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar_one(self):
        return self.value


class FakeDB:
    def __init__(self, is_admin):
        self.is_admin = is_admin

    def execute(self, statement, params=None):
        return FakeResult(self.is_admin)


@pytest.mark.parametrize("status", ["APPROVED", "CLOSED", "REJECTED"])
def test_finalized_task_rejects_new_attachments(status):
    with pytest.raises(HTTPException) as exc:
        _ensure_task_accepts_upload({"status": status}, None, None)
    assert exc.value.status_code == 409


@pytest.mark.parametrize("status", ["ASSIGNED", "ACKNOWLEDGED", "IN_PROGRESS", "BLOCKED", "RETURNED"])
def test_working_task_accepts_attachments(status):
    _ensure_task_accepts_upload({"status": status}, None, None)


def test_submitted_task_pauses_employee_uploads():
    with pytest.raises(HTTPException) as exc:
        _ensure_task_accepts_upload(
            {"status": "SUBMITTED"},
            FakeDB(is_admin=False),
            SimpleNamespace(id="employee"),
        )
    assert exc.value.status_code == 409


def test_submitted_task_still_allows_admin_review_attachments():
    _ensure_task_accepts_upload(
        {"status": "SUBMITTED"},
        FakeDB(is_admin=True),
        SimpleNamespace(id="admin"),
    )

import pytest
from fastapi import HTTPException

from app.ingestion import _ensure_task_accepts_upload


@pytest.mark.parametrize("status", ["APPROVED", "CLOSED", "REJECTED"])
def test_finalized_task_rejects_new_attachments(status):
    with pytest.raises(HTTPException) as exc:
        _ensure_task_accepts_upload({"status": status})
    assert exc.value.status_code == 409


@pytest.mark.parametrize("status", ["ASSIGNED", "ACKNOWLEDGED", "IN_PROGRESS", "BLOCKED", "SUBMITTED", "RETURNED"])
def test_non_final_task_accepts_attachments(status):
    _ensure_task_accepts_upload({"status": status})

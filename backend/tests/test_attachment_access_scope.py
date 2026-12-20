from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.attachments import _require_asset_link_access


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar(self):
        return self.value


class FakeDB:
    def __init__(self, role="staff", note_task=None):
        self.role = role
        self.note_task = note_task

    def execute(self, statement, params=None):
        sql = str(statement)
        if "SELECT role FROM public.users" in sql:
            return FakeResult(self.role)
        if "SELECT task_id::text FROM public.work_task_notes" in sql:
            return FakeResult(self.note_task)
        raise AssertionError(f"Unexpected SQL: {sql}")


def test_asset_owner_can_link_own_direct_upload():
    user_id = uuid4()
    asset = {"uploaded_by_user_id": user_id, "context_type": "DIRECT_UPLOAD", "context_id": None}
    _require_asset_link_access(FakeDB(), asset, SimpleNamespace(id=user_id), "TASK", str(uuid4()))


def test_admin_can_link_asset_from_any_owner():
    asset = {"uploaded_by_user_id": uuid4(), "context_type": "DIRECT_UPLOAD", "context_id": None}
    _require_asset_link_access(FakeDB(role="system_admin"), asset, SimpleNamespace(id=uuid4()), "TASK", str(uuid4()))


def test_non_owner_cannot_link_another_users_direct_upload():
    asset = {"uploaded_by_user_id": uuid4(), "context_type": "DIRECT_UPLOAD", "context_id": None}
    with pytest.raises(HTTPException) as exc:
        _require_asset_link_access(FakeDB(), asset, SimpleNamespace(id=uuid4()), "TASK", str(uuid4()))
    assert exc.value.status_code == 403


def test_task_note_asset_can_only_be_linked_to_its_parent_task():
    user_id = uuid4()
    task_id = str(uuid4())
    note_id = str(uuid4())
    asset = {"uploaded_by_user_id": uuid4(), "context_type": "TASK_NOTE", "context_id": note_id}
    _require_asset_link_access(
        FakeDB(note_task=task_id), asset, SimpleNamespace(id=user_id), "TASK", task_id
    )
    with pytest.raises(HTTPException):
        _require_asset_link_access(
            FakeDB(note_task=task_id), asset, SimpleNamespace(id=user_id), "TASK", str(uuid4())
        )

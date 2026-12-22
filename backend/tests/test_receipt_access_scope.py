from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.receipts import _require_receipt_access


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar(self):
        return self.value

    def scalar_one(self):
        return self.value


class FakeDB:
    def __init__(self, role, accessible=False):
        self.role = role
        self.accessible = accessible

    def execute(self, statement, params=None):
        sql = str(statement)
        if "SELECT EXISTS (" in sql:
            return FakeResult(str(self.role or "").lower() in {"admin", "system_admin", "super_admin"})
        if "FROM public.document_receipts r" in sql:
            return FakeResult(1 if self.accessible else None)
        raise AssertionError(f"Unexpected SQL in receipt access test: {sql}")


def test_admin_can_read_any_receipt():
    _require_receipt_access(
        FakeDB("system_admin"),
        str(uuid4()),
        SimpleNamespace(id=uuid4()),
    )


def test_user_with_assigned_receipt_can_read_it():
    _require_receipt_access(
        FakeDB("staff", accessible=True),
        str(uuid4()),
        SimpleNamespace(id=uuid4()),
    )


def test_user_cannot_read_unassigned_receipt():
    with pytest.raises(HTTPException) as exc:
        _require_receipt_access(
            FakeDB("staff", accessible=False),
            str(uuid4()),
            SimpleNamespace(id=uuid4()),
        )
    assert exc.value.status_code == 404

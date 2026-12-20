from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.task_workbench import _require_task_access


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar(self):
        return self.value


class FakeSession:
    def __init__(self, *, role="staff", is_admin_role=False, assigned=False):
        self.role = role
        self.is_admin_role = is_admin_role
        self.assigned = assigned

    def execute(self, statement, params=None):
        sql = str(statement)
        if "SELECT role FROM public.users" in sql:
            return FakeResult(self.role)
        if "SELECT 1 FROM public.user_roles" in sql:
            return FakeResult(1 if self.is_admin_role else None)
        if "FROM public.user_post_assignments" in sql:
            return FakeResult(1 if self.assigned else None)
        raise AssertionError(f"Unexpected SQL in access test: {sql}")


def test_assigned_user_can_access_task_workbench():
    user_id = uuid4()
    task = {"assigned_to_post_id": uuid4()}
    _require_task_access(
        FakeSession(assigned=True),
        SimpleNamespace(id=user_id),
        task,
    )


def test_unassigned_user_cannot_access_task_workbench():
    task = {"assigned_to_post_id": uuid4()}
    with pytest.raises(HTTPException) as exc:
        _require_task_access(
            FakeSession(assigned=False),
            SimpleNamespace(id=uuid4()),
            task,
        )
    assert exc.value.status_code == 404


def test_admin_can_access_task_workbench_without_post_assignment():
    task = {"assigned_to_post_id": uuid4()}
    _require_task_access(
        FakeSession(role="admin", assigned=False),
        SimpleNamespace(id=uuid4()),
        task,
    )

from uuid import uuid4

from app.tasks import _can_access


def test_admin_with_read_all_can_access_any_task():
    task = {"assigned_to_user_id": uuid4(), "assigned_by_user_id": uuid4()}
    assert _can_access(task, uuid4(), {"tasks.read_all"}) is True


def test_user_can_access_task_assigned_to_them():
    user_id = uuid4()
    task = {"assigned_to_user_id": user_id, "assigned_by_user_id": uuid4()}
    assert _can_access(task, user_id, {"tasks.read_own"}) is True


def test_user_cannot_access_task_assigned_to_someone_else_even_if_they_created_it():
    user_id = uuid4()
    task = {"assigned_to_user_id": uuid4(), "assigned_by_user_id": user_id}
    assert _can_access(task, user_id, {"tasks.read_own"}) is False


def test_user_cannot_access_unrelated_task():
    task = {"assigned_to_user_id": uuid4(), "assigned_by_user_id": uuid4()}
    assert _can_access(task, uuid4(), {"tasks.read_own"}) is False

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.department_access import (
    ensure_document_department_access,
    ensure_document_read_access,
)


def test_admin_can_access_document_across_departments():
    user = SimpleNamespace(role="admin", department_id="A")
    document = SimpleNamespace(department_id="B")
    ensure_document_department_access(user, document)


def test_department_user_can_access_own_department():
    user = SimpleNamespace(role="department_user", department_id="A")
    document = SimpleNamespace(department_id="A")
    ensure_document_read_access(user, document)


def test_department_user_cannot_access_other_department():
    user = SimpleNamespace(role="department_user", department_id="A")
    document = SimpleNamespace(department_id="B")

    with pytest.raises(HTTPException) as exc:
        ensure_document_read_access(user, document)

    assert exc.value.status_code == 403


def test_missing_department_scope_fails_closed():
    user = SimpleNamespace(role="viewer", department_id=None)
    document = SimpleNamespace(department_id="A")

    with pytest.raises(HTTPException) as exc:
        ensure_document_read_access(user, document)

    assert exc.value.status_code == 403


def test_unknown_role_cannot_read_documents():
    user = SimpleNamespace(role="staff", department_id="A")
    document = SimpleNamespace(department_id="A")

    with pytest.raises(HTTPException) as exc:
        ensure_document_read_access(user, document)

    assert exc.value.status_code == 403

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.auth import get_db
from app.permissions import require_roles
from app.current_user import get_current_user


class FakeResult:
    def __init__(self, values):
        self.values = values

    def scalars(self):
        return self

    def all(self):
        return self.values

    def scalar_one_or_none(self):
        return self.values[0] if self.values else None


class FakeDB:
    def __init__(self, role):
        self.role = role

    def execute(self, statement, params=None):
        sql = str(statement)
        if "SELECT LOWER(r.role_code)" in sql:
            return FakeResult([self.role] if self.role else [])
        if "SELECT LOWER(role)" in sql:
            return FakeResult([self.role] if self.role else [])
        raise AssertionError(f"Unexpected SQL in role test: {sql}")


def build_app(role):
    app = FastAPI()
    user_id = uuid4()

    def fake_current_user():
        return SimpleNamespace(id=user_id, role=role)

    def fake_db():
        return FakeDB(role)

    app.dependency_overrides[get_current_user] = fake_current_user
    app.dependency_overrides[get_db] = fake_db

    @app.get("/admin")
    def admin_route(user=Depends(require_roles("admin"))):
        return {"role": user.role}

    return app


def test_admin_role_is_allowed():
    client = TestClient(build_app("admin"))
    response = client.get("/admin")

    assert response.status_code == 200
    assert response.json()["role"] == "admin"


@pytest.mark.parametrize("role", ["viewer", "department_user"])
def test_non_admin_roles_are_forbidden(role):
    client = TestClient(build_app(role))
    response = client.get("/admin")

    assert response.status_code == 403
    assert response.json()["detail"] == "Role not allowed."

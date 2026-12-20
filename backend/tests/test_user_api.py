from fastapi.testclient import TestClient

from app.main import app


def test_legacy_user_endpoint_is_not_mounted():
    """The old ORM-backed /users API was removed to avoid bypassing RBAC."""
    response = TestClient(app).get("/users")
    assert response.status_code == 404


def test_rebuilt_user_administration_endpoint_requires_authentication():
    """The supported user API is the rebuilt-schema endpoint, not /users."""
    response = TestClient(app).get("/api/admin/users")
    assert response.status_code == 401

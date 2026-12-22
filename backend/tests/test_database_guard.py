import pytest
from fastapi import HTTPException

from app.config import settings
from app.database_guard import (
    configured_database_name,
    require_configured_database,
)


class _Result:
    def __init__(self, value):
        self.value = value

    def scalar_one(self):
        return self.value


class _Session:
    def __init__(self, current_database):
        self.current_database = current_database

    def execute(self, statement):
        return _Result(self.current_database)


def test_configured_database_name_comes_from_selected_database_url(monkeypatch):
    monkeypatch.setattr(
        settings,
        "database_url",
        "postgresql://smartdms:secret@localhost:5432/smartdms_test_clean",
    )

    assert configured_database_name() == "smartdms_test_clean"


def test_guard_allows_connection_to_selected_database(monkeypatch):
    monkeypatch.setattr(
        settings,
        "database_url",
        "postgresql://smartdms:secret@localhost:5432/smartdms_test_clean",
    )

    require_configured_database(_Session("smartdms_test_clean"), "test operation")


def test_guard_rejects_connection_to_different_database(monkeypatch):
    monkeypatch.setattr(
        settings,
        "database_url",
        "postgresql://smartdms:secret@localhost:5432/smartdms_test_clean",
    )

    with pytest.raises(HTTPException) as exc:
        require_configured_database(_Session("smartdms_rebuild"), "test operation")

    assert exc.value.status_code == 503
    assert "smartdms_test_clean" in exc.value.detail
    assert "smartdms_rebuild" in exc.value.detail


def test_guard_fails_closed_when_database_url_has_no_database(monkeypatch):
    monkeypatch.setattr(
        settings,
        "database_url",
        "postgresql://smartdms:secret@localhost:5432",
    )

    with pytest.raises(RuntimeError, match="does not specify a database"):
        configured_database_name()

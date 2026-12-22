from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import database_safety


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar_one(self):
        return self.value


class FakeSession:
    def __init__(self, database_name):
        self.database_name = database_name

    def execute(self, statement):
        assert "current_database()" in str(statement)
        return FakeResult(self.database_name)


def test_selected_clean_database_is_allowed(monkeypatch):
    monkeypatch.setattr(
        database_safety,
        "settings",
        SimpleNamespace(
            database_url="postgresql://user:pass@localhost/smartdms_test_clean",
            protected_database_names={"smartdms_rebuild", "smartdms_test"},
        ),
    )

    database_safety.require_configured_database(
        FakeSession("smartdms_test_clean"), "receipt operation"
    )


def test_mismatched_database_is_blocked(monkeypatch):
    monkeypatch.setattr(
        database_safety,
        "settings",
        SimpleNamespace(
            database_url="postgresql://user:pass@localhost/smartdms_test_clean",
            protected_database_names={"smartdms_rebuild", "smartdms_test"},
        ),
    )

    with pytest.raises(HTTPException) as exc:
        database_safety.require_configured_database(
            FakeSession("smartdms_rebuild"), "receipt operation"
        )

    assert exc.value.status_code == 503
    assert "smartdms_test_clean" in exc.value.detail
    assert "smartdms_rebuild" in exc.value.detail


def test_rebuild_database_remains_the_default_target(monkeypatch):
    monkeypatch.setattr(
        database_safety,
        "settings",
        SimpleNamespace(
            database_url="postgresql://user:pass@localhost/smartdms_rebuild",
            protected_database_names=set(),
        ),
    )

    database_safety.require_configured_database(
        FakeSession("smartdms_rebuild"), "draft operation"
    )



def test_protected_rebuild_database_is_blocked_even_when_selected(monkeypatch):
    monkeypatch.setattr(
        database_safety,
        "settings",
        SimpleNamespace(
            database_url="postgresql://user:pass@localhost/smartdms_rebuild",
            protected_database_names={"smartdms_rebuild", "smartdms_test"},
        ),
    )

    with pytest.raises(HTTPException) as exc:
        database_safety.require_configured_database(
            FakeSession("smartdms_rebuild"), "receipt operation"
        )

    assert exc.value.status_code == 503
    assert "protected databases" in exc.value.detail

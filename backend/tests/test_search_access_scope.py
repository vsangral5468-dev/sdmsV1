from types import SimpleNamespace
from uuid import uuid4

from app.search import _allowed_document_ids
from app.services.opensearch_service import _build_filters


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar(self):
        return self.value

    def scalar_one(self):
        return self.value

    def scalars(self):
        return self

    def all(self):
        return self.value


class FakeDB:
    def __init__(self, role, document_ids=None):
        self.role = role
        self.document_ids = document_ids or []
        self.scope_sql = ""

    def execute(self, statement, params=None):
        sql = str(statement)
        if "SELECT EXISTS (" in sql:
            return FakeResult(str(self.role or "").lower() in {"admin", "system_admin", "super_admin"})
        if "SELECT DISTINCT scoped.asset_id" in sql:
            self.scope_sql = sql
            return FakeResult(self.document_ids)
        raise AssertionError(f"Unexpected SQL in search scope test: {sql}")


def test_admin_search_scope_is_unrestricted():
    assert _allowed_document_ids(
        FakeDB("system_admin"),
        SimpleNamespace(id=uuid4()),
    ) is None


def test_ordinary_user_search_scope_contains_only_sql_authorised_ids():
    allowed = [str(uuid4()), str(uuid4())]
    result = _allowed_document_ids(
        FakeDB("staff", allowed),
        SimpleNamespace(id=uuid4()),
    )
    assert result == allowed


def test_ordinary_user_with_no_authorised_documents_is_deny_all():
    result = _allowed_document_ids(
        FakeDB("staff", []),
        SimpleNamespace(id=uuid4()),
    )
    assert result == []


def test_empty_search_acl_generates_match_none_filter():
    assert _build_filters({"allowed_document_ids": []}) == [{"match_none": {}}]


def test_search_acl_generates_document_id_terms_filter():
    allowed = [str(uuid4())]
    assert _build_filters({"allowed_document_ids": allowed}) == [
        {"terms": {"document_id": allowed}}
    ]


def test_search_acl_includes_dak_owner_and_active_post_assignment():
    db = FakeDB("staff", [str(uuid4())])
    _allowed_document_ids(db, SimpleNamespace(id=uuid4()))
    assert "created_for_user_id" in db.scope_sql
    assert "user_post_assignments" in db.scope_sql
    assert "upa.valid_to IS NULL" in db.scope_sql

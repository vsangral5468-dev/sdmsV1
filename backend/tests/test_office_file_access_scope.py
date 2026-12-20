from app.office_files import _office_file_access_clause


def test_office_file_scope_includes_creator_and_created_for_owner():
    clause = _office_file_access_clause("f")
    assert "f.created_by_user_id::text = :uid" in clause
    assert "f.created_for_user_id::text = :uid" in clause


def test_office_file_scope_includes_active_responsible_post_assignment():
    clause = _office_file_access_clause("f")
    assert "f.responsible_post_id::text" in clause
    assert "upa.valid_to IS NULL" in clause


def test_office_file_scope_includes_linked_dak_and_assigned_task():
    clause = _office_file_access_clause("f")
    assert "public.document_receipts" in clause
    assert "r.created_for_user_id::text = :uid" in clause
    assert "wt.assigned_to_user_id::text = :uid" in clause


def test_office_file_scope_includes_legacy_workflow_task_assignment():
    clause = _office_file_access_clause("f")
    assert "public.workflow_tasks" in clause
    assert "wft.assigned_to_user_id::text = :uid" in clause

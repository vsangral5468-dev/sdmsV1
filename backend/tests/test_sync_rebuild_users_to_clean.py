from scripts.sync_rebuild_users_to_clean import TABLES, insert_rows


class RecordingConnection:
    def __init__(self):
        self.statement = None
        self.parameters = None

    def execute(self, statement, parameters):
        self.statement = str(statement)
        self.parameters = parameters


def test_identity_tables_are_copied_in_foreign_key_order():
    names = [name for name, _ in TABLES]
    assert names == [
        "app_permissions",
        "app_roles",
        "role_permissions",
        "users",
        "user_roles",
        "user_post_assignments",
    ]


def test_user_role_links_are_inserted_without_overwriting_existing_links():
    connection = RecordingConnection()
    rows = [{"user_id": "u1", "role_id": "r1", "assigned_by_user_id": None}]

    processed = insert_rows(connection, "user_roles", rows, ("user_id", "role_id"))

    assert processed == 1
    assert 'ON CONFLICT ("user_id", "role_id") DO NOTHING' in connection.statement
    assert connection.parameters == rows


def test_user_rows_upsert_by_stable_id_and_preserve_password_hash():
    connection = RecordingConnection()
    rows = [{
        "id": "u1",
        "username": "officer",
        "email": "officer@example.test",
        "password_hash": "existing-hash",
    }]

    processed = insert_rows(connection, "users", rows, ("id",))

    assert processed == 1
    assert 'ON CONFLICT ("id") DO UPDATE SET' in connection.statement
    assert '"password_hash" = EXCLUDED."password_hash"' in connection.statement
    assert connection.parameters == rows


def test_empty_table_does_not_issue_an_insert():
    connection = RecordingConnection()

    assert insert_rows(connection, "users", [], ("id",)) == 0
    assert connection.statement is None

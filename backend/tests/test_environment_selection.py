import app.environment as environment


def test_selected_env_file_defaults_to_backend_dotenv(tmp_path, monkeypatch):
    default_env = tmp_path / ".env"
    default_env.write_text("SMARTDMS_ENV=development", encoding="utf-8")
    monkeypatch.setattr(environment, "BACKEND_DIR", tmp_path)
    monkeypatch.delenv("SMARTDMS_ENV_FILE", raising=False)

    assert environment.selected_env_file() == default_env


def test_selected_env_file_accepts_backend_relative_path(tmp_path, monkeypatch):
    test_env = tmp_path / ".env.test"
    test_env.write_text("SMARTDMS_ENV=development", encoding="utf-8")
    monkeypatch.setattr(environment, "BACKEND_DIR", tmp_path)
    monkeypatch.setenv("SMARTDMS_ENV_FILE", ".env.test")

    assert environment.selected_env_file() == test_env


def test_selected_env_file_accepts_absolute_path(tmp_path, monkeypatch):
    env_file = tmp_path / ".env.test"
    env_file.write_text("DATABASE_URL=postgresql://test", encoding="utf-8")
    monkeypatch.setenv("SMARTDMS_ENV_FILE", str(env_file))

    assert environment.selected_env_file() == env_file.resolve()


def test_selected_env_file_fails_closed_when_missing(tmp_path, monkeypatch):
    missing = tmp_path / "missing.env"
    monkeypatch.setenv("SMARTDMS_ENV_FILE", str(missing))

    try:
        environment.selected_env_file()
    except FileNotFoundError as exc:
        assert "environment file does not exist" in str(exc)
    else:
        raise AssertionError("A missing explicitly selected env file must fail")

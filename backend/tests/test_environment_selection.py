from pathlib import Path

import pytest

from app.environment import BACKEND_DIR, selected_env_file


def test_selected_env_file_defaults_to_backend_dotenv(monkeypatch):
    monkeypatch.delenv("SMARTDMS_ENV_FILE", raising=False)

    assert selected_env_file() == BACKEND_DIR / ".env"


def test_selected_env_file_accepts_backend_relative_path(tmp_path, monkeypatch):
    test_env = BACKEND_DIR / ".env.test"
    monkeypatch.setenv("SMARTDMS_ENV_FILE", ".env.test")
    try:
        assert selected_env_file() == test_env.resolve()
    finally:
        monkeypatch.delenv("SMARTDMS_ENV_FILE", raising=False)


def test_selected_env_file_accepts_absolute_path(tmp_path, monkeypatch):
    env_file = tmp_path / ".env.test"
    env_file.write_text("DATABASE_URL=postgresql://test", encoding="utf-8")
    monkeypatch.setenv("SMARTDMS_ENV_FILE", str(env_file))

    assert selected_env_file() == env_file.resolve()


def test_selected_env_file_fails_closed_when_missing(tmp_path, monkeypatch):
    missing = tmp_path / "missing.env"
    monkeypatch.setenv("SMARTDMS_ENV_FILE", str(missing))

    with pytest.raises(FileNotFoundError, match="environment file does not exist"):
        selected_env_file()

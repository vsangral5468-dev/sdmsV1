"""Resolve the environment file used by the API and Alembic."""

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent


def selected_env_file() -> Path:
    """Return the selected backend environment file.

    SMARTDMS_ENV_FILE may be an absolute path or a path relative to backend/.
    The default remains .env, preserving the existing startup behavior.
    """
    configured_path = Path(os.getenv("SMARTDMS_ENV_FILE", ".env"))
    env_path = configured_path if configured_path.is_absolute() else BACKEND_DIR / configured_path
    env_path = env_path.resolve()

    if not env_path.is_file():
        raise FileNotFoundError(
            f"SmartDMS environment file does not exist: {env_path}"
        )

    return env_path

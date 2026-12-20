"""Short-lived, permission-checked handoff tickets for the Windows Office companion."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.attachments import _receipt_access, _task_access, _user_role
from app.config import settings
from app.current_user import get_current_user, get_db
from app.documents import _is_admin
from app.office_files import _guard_database, _require_permission

router = APIRouter(prefix="/api/office-open", tags=["Desktop Office"])


def _secret() -> bytes:
    value = settings.smartdms_jwt_secret
    if not value:
        raise HTTPException(503, "SMARTDMS_JWT_SECRET must be configured for desktop document opening.")
    return value.encode("utf-8")


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _sign(claims: dict) -> str:
    payload = _b64(json.dumps(claims, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    signature = _b64(hmac.new(_secret(), payload.encode("ascii"), hashlib.sha256).digest())
    return f"{payload}.{signature}"


def _verify(ticket: str) -> dict:
    try:
        payload, supplied = ticket.split(".", 1)
        expected = _b64(hmac.new(_secret(), payload.encode("ascii"), hashlib.sha256).digest())
        if not hmac.compare_digest(supplied, expected):
            raise ValueError("signature")
        raw = base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
        claims = json.loads(raw)
        if int(claims.get("exp", 0)) < int(time.time()):
            raise ValueError("expired")
        if claims.get("kind") not in {"document_asset", "central_document"}:
            raise ValueError("kind")
        return claims
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(401, "Desktop-open ticket is invalid or expired.") from exc


def _resolve_asset(db: Session, kind: str, asset_id: str, user) -> tuple[Path, str, str]:
    if kind == "document_asset":
        row = db.execute(text("""
            SELECT id::text AS id, created_by_user_id::text AS owner_id,
                   stored_filename, storage_key, original_filename, mime_type
            FROM public.document_assets WHERE id::text=:id
        """), {"id": asset_id}).mappings().first()
        if not row:
            raise HTTPException(404, "Document asset not found.")
        if not _is_admin(db, user.id) and row["owner_id"] != str(user.id):
            raise HTTPException(403, "You cannot access this document.")
        root = Path(settings.vault_root)
        if not root.is_absolute():
            root = (Path.cwd() / root).resolve()
        else:
            root = root.resolve()

        # DAK/TASK ingestion assets are stored under the ingestion directory;
        # direct uploads are stored under documents/. Resolve the authoritative
        # storage_key first, then retain a safe legacy fallback for older rows.
        storage_key = str(row["storage_key"] or "").strip()
        if storage_key:
            candidate = Path(storage_key)
            path = candidate.resolve() if candidate.is_absolute() else (root / candidate).resolve()
        else:
            stored_name = Path(str(row["stored_filename"] or "")).name
            if not stored_name:
                raise HTTPException(404, "Stored document filename is missing.")
            path = (root / "documents" / stored_name).resolve()

        try:
            path.relative_to(root)
        except ValueError:
            raise HTTPException(400, "Invalid stored document path.")
        return path, str(row["original_filename"] or path.name), str(row["mime_type"] or "application/octet-stream")

    row = db.execute(text("""
        SELECT id::text AS id, file_path, original_filename, mime_type,
               context_type, context_id::text AS context_id,
               office_file_id::text AS office_file_id
        FROM public.central_documents WHERE id::text=:id
    """), {"id": asset_id}).mappings().first()
    if not row:
        raise HTTPException(404, "Attached document not found.")

    if row["office_file_id"]:
        _guard_database(db)
        _require_permission(db, user, "files.read")
    else:
        context = str(row["context_type"] or "").upper()
        if context == "DAK" and row["context_id"]:
            _receipt_access(db, str(row["context_id"]), user)
        elif context == "TASK_NOTE" and row["context_id"]:
            note = db.execute(text("""
                SELECT task_id::text AS task_id FROM public.work_task_notes
                WHERE id::text=:id
            """), {"id": row["context_id"]}).mappings().first()
            if not note:
                raise HTTPException(404, "Task note not found.")
            _task_access(db, note["task_id"], user)
        elif context in {"TASK", "TASK_ATTACHMENT"} and row["context_id"]:
            _task_access(db, str(row["context_id"]), user)
        elif context == "DIRECT_UPLOAD":
            if _user_role(db, user) != "admin":
                raise HTTPException(403, "You cannot access this direct upload.")
        elif _user_role(db, user) != "admin":
            raise HTTPException(403, "You cannot access this document.")

    path = Path(str(row["file_path"] or ""))
    if not path.is_absolute():
        path = (Path.cwd() / path).resolve()
    return path, str(row["original_filename"] or path.name), str(row["mime_type"] or "application/octet-stream")


@router.post("/ticket/{kind}/{asset_id}")
def create_desktop_open_ticket(
    kind: str,
    asset_id: str,
    db: Annotated[Session, Depends(get_db)],
    user=Depends(get_current_user),
):
    """Issue a 90-second signed ticket after checking the caller's normal file permissions."""
    if kind not in {"document_asset", "central_document"}:
        raise HTTPException(404, "Unsupported document source.")
    path, filename, mime_type = _resolve_asset(db, kind, asset_id, user)
    if not path.is_file():
        raise HTTPException(404, "The stored document file is missing.")
    ticket = _sign({
        "kind": kind,
        "asset_id": asset_id,
        "user_id": str(user.id),
        "filename": filename,
        "mime_type": mime_type,
        "exp": int(time.time()) + 90,
    })
    return {
        "ticket": ticket,
        "filename": filename,
        "mime_type": mime_type,
        "expires_in": 90,
        "launch_uri": f"smartdms://open?ticket={quote(ticket, safe='')}&documentId={quote(asset_id, safe='')}&filename={quote(filename, safe='')}",
    }


@router.get("/content/{ticket}")
def download_for_desktop_companion(
    ticket: str,
    db: Annotated[Session, Depends(get_db)],
):
    """Redeem a short-lived ticket; access is rechecked before streaming the file."""
    claims = _verify(ticket)
    try:
        user_id = UUID(str(claims["user_id"]))
    except (KeyError, ValueError) as exc:
        raise HTTPException(401, "Desktop-open ticket is invalid or expired.") from exc
    user = SimpleNamespace(id=user_id)
    path, filename, mime_type = _resolve_asset(db, claims["kind"], claims["asset_id"], user)
    if not path.is_file():
        raise HTTPException(404, "The stored document file is missing.")
    return FileResponse(
        str(path),
        media_type=mime_type,
        filename=filename,
        content_disposition_type="attachment",
    )

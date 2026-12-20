import hashlib
import os
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import get_db
from app.current_user import get_current_user

router = APIRouter(prefix="/api/attachments", tags=["Attachments"])

# Legacy attachment routes are kept for compatibility. New uploads should use
# /api/ingestion/upload-and-index so extraction and OpenSearch indexing run too.
UPLOAD_DIR = Path("E:/SmartDMS/backend/uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


def _user_role(db: Session, user) -> str:
    return str(
        db.execute(
            text("SELECT role FROM public.users WHERE id = :uid"),
            {"uid": user.id},
        ).scalar() or ""
    ).lower()


def _task_access(db: Session, task_id: str, user) -> dict:
    task = db.execute(
        text("""
            SELECT id, receipt_id, assigned_to_user_id, assigned_by_user_id, status
            FROM public.work_tasks
            WHERE id = CAST(:task_id AS uuid)
        """),
        {"task_id": task_id},
    ).mappings().first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if _user_role(db, user) not in {"admin", "system_admin", "super_admin"} and str(user.id) != str(task["assigned_to_user_id"]):
        raise HTTPException(status_code=403, detail="You cannot access this task")
    return dict(task)


def _require_asset_link_access(db: Session, asset: dict, user, target_type: str, target_id: str) -> None:
    if _user_role(db, user) in {"admin", "system_admin", "super_admin"}:
        return
    if str(asset.get("uploaded_by_user_id") or "") == str(user.id):
        return
    context_type = str(asset.get("context_type") or "").upper()
    context_id = str(asset.get("context_id") or "")
    if context_type == target_type and context_id == target_id:
        return
    if target_type == "TASK" and context_type == "TASK_NOTE" and context_id:
        note_task = db.execute(
            text("SELECT task_id::text FROM public.work_task_notes WHERE id::text = :note_id"),
            {"note_id": context_id},
        ).scalar()
        if note_task == target_id:
            return
    raise HTTPException(status_code=403, detail="You cannot link another user's document to this record")


def _receipt_access(db: Session, receipt_id: str, user) -> None:
    receipt = db.execute(
        text("""
            SELECT id FROM public.document_receipts
            WHERE id::text = :receipt_id
        """),
        {"receipt_id": receipt_id},
    ).first()
    if not receipt:
        raise HTTPException(status_code=404, detail="DAK receipt not found")
    if _user_role(db, user) not in {"admin", "system_admin", "super_admin"}:
        assigned = db.execute(
            text("""
                SELECT 1
                FROM public.document_receipts r
                WHERE r.id::text = :receipt_id
                  AND (
                    r.created_for_user_id::text = :uid
                    OR EXISTS (
                        SELECT 1 FROM public.work_tasks wt
                        WHERE wt.receipt_id::text = r.id::text
                          AND wt.assigned_to_user_id::text = :uid
                    )
                    OR EXISTS (
                        SELECT 1 FROM public.user_post_assignments upa
                        WHERE upa.user_id::text = :uid
                          AND upa.post_id::text = r.assigned_post_id::text
                          AND upa.valid_to IS NULL
                    )
                  )
                LIMIT 1
            """),
            {"receipt_id": receipt_id, "uid": str(user.id)},
        ).first()
        if not assigned:
            raise HTTPException(status_code=403, detail="This DAK is not assigned to your account")


@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    receipt_id: str | None = Form(default=None),
    retention_type: str = Form(default="TEMP"),
    attachment_role: str = Form(default="SUPPORTING"),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """Compatibility upload route. Prefer /api/ingestion/upload-and-index."""
    retention_type = retention_type.strip().upper()
    if retention_type not in {"TEMP", "PERM"}:
        raise HTTPException(status_code=422, detail="retention_type must be TEMP or PERM")

    if receipt_id:
        _receipt_access(db, receipt_id, user)

    original_name = Path(file.filename or "upload.bin").name
    extension = Path(original_name).suffix.lower()
    asset_id = str(uuid.uuid4())
    stored_name = f"{asset_id}{extension}"
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    file_path = UPLOAD_DIR / stored_name

    content = await file.read()
    if not content:
        raise HTTPException(status_code=422, detail="Uploaded file is empty")

    digest = hashlib.sha256(content).hexdigest()
    try:
        file_path.write_bytes(content)
        db.execute(
            text("""
                INSERT INTO public.central_documents
                    (id, original_filename, system_filename, file_path, mime_type,
                     file_size_bytes, context_type, context_id, uploaded_by_user_id,
                     es_index_status, created_at, updated_at, retention_type,
                     attachment_role, sha256_hash, file_extension)
                VALUES
                    (CAST(:id AS uuid), :original_name, :stored_name, :file_path,
                     :mime_type, :file_size, :context_type, :context_id,
                     CAST(:user_id AS uuid), 'PENDING', now(), now(), :retention,
                     :attachment_role, :sha256, :extension)
            """),
            {
                "id": asset_id,
                "original_name": original_name,
                "stored_name": stored_name,
                "file_path": str(file_path),
                "mime_type": file.content_type or "application/octet-stream",
                "file_size": len(content),
                "context_type": "DAK" if receipt_id else "DIRECT_UPLOAD",
                "context_id": receipt_id,
                "user_id": str(user.id),
                "retention": retention_type,
                "attachment_role": attachment_role,
                "sha256": digest,
                "extension": extension,
            },
        )

        if receipt_id:
            db.execute(
                text("""
                    INSERT INTO public.receipt_attachments
                        (id, receipt_id, original_filename, stored_filename, storage_key,
                         mime_type, file_extension, file_size_bytes, sha256_hash,
                         attachment_role, is_primary, uploaded_by_user_id, uploaded_at,
                         scan_status, ocr_status, integrity_status)
                    VALUES
                        (:id, :receipt_id, :original_name, :stored_name, :storage_key,
                         :mime_type, :extension, :file_size, :sha256,
                         :attachment_role, false, :user_id, now(),
                         'PENDING', 'PENDING', 'HASH_VERIFIED')
                """),
                {
                    "id": asset_id,
                    "receipt_id": receipt_id,
                    "original_name": original_name,
                    "stored_name": stored_name,
                    "storage_key": str(file_path),
                    "mime_type": file.content_type or "application/octet-stream",
                    "extension": extension,
                    "file_size": len(content),
                    "sha256": digest,
                    "attachment_role": attachment_role,
                    "user_id": str(user.id),
                },
            )
        db.commit()
    except Exception as exc:
        db.rollback()
        try:
            file_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise HTTPException(status_code=500, detail=f"Attachment upload failed: {exc!s}") from exc

    return {
        "asset_id": asset_id,
        "file_name": original_name,
        "retention_type": retention_type,
        "indexed": False,
        "message": "Uploaded through compatibility route; use ingestion upload for extraction and indexing.",
    }


@router.post("/receipts/{receipt_id}")
def link_attachment_to_receipt(
    receipt_id: str,
    asset_id: str,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """Link an existing central_documents asset to a DAK using the real schema."""
    _receipt_access(db, receipt_id, user)
    asset = db.execute(
        text("""
            SELECT id, original_filename, system_filename, file_path, mime_type,
                   file_extension, file_size_bytes, sha256_hash,
                   uploaded_by_user_id, context_type, context_id
            FROM public.central_documents
            WHERE id::text = :asset_id
        """),
        {"asset_id": asset_id},
    ).mappings().first()
    if not asset:
        raise HTTPException(status_code=404, detail="Document asset not found")
    _require_asset_link_access(db, dict(asset), user, "DAK", receipt_id)

    try:
        db.execute(
            text("""
                INSERT INTO public.receipt_attachments
                    (id, receipt_id, original_filename, stored_filename, storage_key,
                     mime_type, file_extension, file_size_bytes, sha256_hash,
                     attachment_role, is_primary, uploaded_by_user_id, uploaded_at,
                     scan_status, ocr_status, integrity_status)
                VALUES
                    (:id, :receipt_id, :original_name, :stored_name, :storage_key,
                     :mime_type, :extension, :file_size, :sha256,
                     'SUPPORTING', false, :user_id, now(),
                     'PENDING', 'PENDING', 'HASH_VERIFIED')
                ON CONFLICT (id) DO NOTHING
            """),
            {
                "id": str(uuid.uuid4()),
                "receipt_id": receipt_id,
                "original_name": asset["original_filename"],
                "stored_name": asset["system_filename"],
                "storage_key": asset["file_path"],
                "mime_type": asset["mime_type"],
                "extension": asset["file_extension"],
                "file_size": asset["file_size_bytes"],
                "sha256": asset["sha256_hash"],
                "user_id": str(user.id),
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"status": "linked", "receipt_id": receipt_id, "asset_id": asset_id}


@router.post("/tasks/{task_id}")
def link_attachment_to_task(
    task_id: str,
    asset_id: str,
    note_id: str | None = None,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """Link an existing central_documents asset to a task or its note."""
    task = _task_access(db, task_id, user)
    if str(task.get("status") or "").upper() in {"APPROVED", "CLOSED", "REJECTED"}:
        raise HTTPException(status_code=409, detail="Task is finalized; new attachments cannot be linked.")
    asset = db.execute(
        text("""
            SELECT id, uploaded_by_user_id, context_type, context_id
            FROM public.central_documents WHERE id::text = :asset_id
        """),
        {"asset_id": asset_id},
    ).mappings().first()
    if not asset:
        raise HTTPException(status_code=404, detail="Document asset not found")
    _require_asset_link_access(db, dict(asset), user, "TASK", task_id)

    if note_id:
        note = db.execute(
            text("""
                SELECT id FROM public.work_task_notes
                WHERE id = CAST(:note_id AS uuid)
                  AND task_id = CAST(:task_id AS uuid)
            """),
            {"note_id": note_id, "task_id": task_id},
        ).first()
        if not note:
            raise HTTPException(status_code=404, detail="Task note not found")

    try:
        db.execute(
            text("""
                INSERT INTO public.task_attachments
                    (id, task_id, note_id, document_asset_id, created_at)
                VALUES
                    (CAST(:id AS uuid), CAST(:task_id AS uuid),
                     CAST(:note_id AS uuid), :asset_id, now())
                ON CONFLICT DO NOTHING
            """),
            {
                "id": str(uuid.uuid4()),
                "task_id": task_id,
                "note_id": note_id,
                "asset_id": asset_id,
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"status": "linked", "task_id": task_id, "asset_id": asset_id}


@router.get("/files/{asset_id}")
def get_file(
    asset_id: str,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """Open a file from central_documents after checking its DAK/task access."""
    row = db.execute(
        text("""
            SELECT id::text AS id, file_path, original_filename, mime_type,
                   context_type, context_id, uploaded_by_user_id
            FROM public.central_documents
            WHERE id::text = :asset_id
        """),
        {"asset_id": asset_id},
    ).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="File metadata not found")

    context_type = str(row["context_type"] or "").upper()
    if _user_role(db, user) in {"admin", "system_admin", "super_admin"}:
        pass
    elif context_type == "DIRECT_UPLOAD":
        if str(row["uploaded_by_user_id"] or "") != str(user.id):
            raise HTTPException(status_code=403, detail="You cannot access another user's direct upload")
    elif context_type == "DAK" and row["context_id"]:
        _receipt_access(db, str(row["context_id"]), user)
    elif context_type == "TASK_NOTE" and row["context_id"]:
        note = db.execute(
            text("""
                SELECT task_id FROM public.work_task_notes
                WHERE id = CAST(:note_id AS uuid)
            """),
            {"note_id": str(row["context_id"])},
        ).first()
        if not note:
            raise HTTPException(status_code=404, detail="Task note not found")
        _task_access(db, str(note[0]), user)
    elif context_type in {"TASK", "TASK_ATTACHMENT"} and row["context_id"]:
        _task_access(db, str(row["context_id"]), user)
    else:
        raise HTTPException(status_code=403, detail="You cannot access this file")

    file_path = Path(row["file_path"])
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="File missing on disk")

    return FileResponse(
        str(file_path),
        media_type=row["mime_type"] or "application/octet-stream",
        filename=row["original_filename"] or file_path.name,
        content_disposition_type="inline",
    )

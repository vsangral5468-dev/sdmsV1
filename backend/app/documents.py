"""Document asset API aligned to the smartdms_rebuild schema."""
from __future__ import annotations

import hashlib
import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.current_user import get_current_user, get_db
from app.services.indexing_worker import process_asset

router = APIRouter(prefix="/documents", tags=["Documents"])
MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024
CHUNK_SIZE = 10 * 1024 * 1024
ALLOWED_EXTENSIONS = {
    ".pdf", ".docx", ".xlsx", ".xls", ".csv", ".pptx", ".txt", ".md",
    ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp",
}


def _is_admin(db: Session, user_id: UUID) -> bool:
    return bool(db.execute(text("""
        SELECT EXISTS (
            SELECT 1 FROM public.users u
            WHERE u.id = :user_id AND u.is_active = TRUE
              AND lower(u.role) IN ('admin', 'system_admin', 'super_admin')
        ) OR EXISTS (
            SELECT 1 FROM public.user_roles ur
            JOIN public.app_roles r ON r.id = ur.role_id
            WHERE ur.user_id = :user_id
              AND r.role_code IN ('SYSTEM_ADMIN', 'ADMIN', 'SUPER_ADMIN')
              AND r.is_active = TRUE
        )
    """), {"user_id": user_id}).scalar_one())


def _asset_view(row) -> dict:
    return {
        "id": str(row["id"]),
        "registry_number": str(row["id"]),
        "title": row["original_filename"],
        "description": row.get("description"),
        "classification": "internal",
        "status": row.get("ocr_status") or row["malware_scan_status"],
        "malware_scan_status": row["malware_scan_status"],
        "ocr_error": row.get("ocr_error"),
        "indexed_at": row.get("indexed_at").isoformat() if row.get("indexed_at") else None,
        "ocr_status": row.get("ocr_status") or row["malware_scan_status"],
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        "updated_at": row["created_at"].isoformat() if row["created_at"] else None,
        "current_version_id": None,
        "original_filename": row["original_filename"],
        "size_bytes": int(row["size_bytes"]),
        "mime_type": row["mime_type"],
        "integrity_status": row["integrity_status"],
        "section_id": str(row["section_id"]) if row.get("section_id") else None,
        "category_id": str(row["category_id"]) if row.get("category_id") else None,
        "subcategory_id": str(row["subcategory_id"]) if row.get("subcategory_id") else None,
        "office_file_id": row.get("office_file_id"),
        "pertains_to_type": row.get("pertains_to_type"),
        "pertains_to_name": row.get("pertains_to_name_snapshot"),
        "pertains_to_rank": row.get("pertains_to_rank_snapshot"),
        "pertains_to_organization": row.get("pertains_to_org_snapshot"),
        "section_name": row.get("section_name"),
        "category_name": row.get("category_name"),
        "subcategory_name": row.get("subcategory_name"),
        "os_document_id": row.get("os_document_id"),
        "chunk_count": row.get("chunk_count", 0),
    }


def _asset_select(where_sql: str):
    return text(f"""
        SELECT da.id, da.original_filename, da.mime_type, da.size_bytes,
               da.created_at, da.malware_scan_status, da.integrity_status,
               da.created_by_user_id,
               COALESCE(da.section_id::text, dr.section_id::text) AS section_id,
               COALESCE(dr.category_id::text, da.category_id::text) AS category_id,
               COALESCE(dr.subcategory_id::text, da.subcategory_id::text) AS subcategory_id,
               COALESCE(da.office_file_id::text, dr.office_file_id::text) AS office_file_id,
               COALESCE(da.pertains_to_type, ofile.pertains_to_type) AS pertains_to_type,
               COALESCE(da.pertains_to_name_snapshot, ofile.pertains_to_name_snapshot) AS pertains_to_name_snapshot,
               COALESCE(da.pertains_to_rank_snapshot, ofile.pertains_to_rank_snapshot) AS pertains_to_rank_snapshot,
               COALESCE(da.pertains_to_org_snapshot, ofile.pertains_to_org_snapshot) AS pertains_to_org_snapshot,
               da.os_document_id, da.chunk_count, da.ocr_status, da.ocr_error, da.indexed_at,
               ou.unit_name AS section_name,
               COALESCE(sc.category_name, dc.category_name) AS category_name,
               COALESCE(ss.subcategory_name, ds.subcategory_name) AS subcategory_name
        FROM public.document_assets da
        LEFT JOIN public.central_documents cd
          ON cd.id::text = da.id::text
        LEFT JOIN public.work_task_notes tn
          ON upper(COALESCE(cd.context_type, da.source_type)) = 'TASK_NOTE'
         AND tn.id::text = cd.context_id::text
        LEFT JOIN public.work_tasks wt
          ON (
               upper(COALESCE(cd.context_type, da.source_type)) = 'TASK'
               AND wt.id::text = cd.context_id::text
             )
             OR (
               upper(COALESCE(cd.context_type, da.source_type)) = 'TASK_NOTE'
               AND wt.id = tn.task_id
             )
        LEFT JOIN public.document_receipts dr
          ON dr.id::text = CASE
               WHEN upper(COALESCE(cd.context_type, da.source_type)) = 'DAK'
                 THEN cd.context_id::text
               ELSE wt.receipt_id::text
             END
        LEFT JOIN public.organization_units ou
          ON ou.id::text = COALESCE(da.section_id, dr.section_id)::text
        LEFT JOIN public.subject_categories sc ON sc.id = dr.category_id
        LEFT JOIN public.subject_subcategories ss ON ss.id = dr.subcategory_id
        LEFT JOIN public.office_files ofile
          ON ofile.id::text = COALESCE(da.office_file_id::text, dr.office_file_id::text)
        LEFT JOIN public.document_categories dc ON dc.id::text = da.category_id::text
        LEFT JOIN public.document_subcategories ds ON ds.id::text = da.subcategory_id::text
        {where_sql}
        ORDER BY da.created_at DESC, da.original_filename
        LIMIT 1000
    """)


def _guess_mime_type(suffix: str) -> str:
    mime_map = {
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".xls": "application/vnd.ms-excel",
        ".csv": "text/csv",
        ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ".txt": "text/plain",
        ".md": "text/markdown",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".tif": "image/tiff",
        ".tiff": "image/tiff",
        ".bmp": "image/bmp",
    }
    return mime_map.get(suffix, "application/octet-stream")


def _uploads_dir() -> Path:
    v = Path(settings.vault_root)
    if not v.is_absolute():
        v = (Path.cwd() / v).resolve()
    d = v / "uploads"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _safe_upload_id(upload_id: str) -> str:
    try:
        return str(UUID(upload_id))
    except ValueError:
        raise HTTPException(status_code=404, detail="Upload session not found.") from None


def _meta_path(upload_id: str) -> Path:
    return _uploads_dir() / f"{_safe_upload_id(upload_id)}.json"


def _part_path(upload_id: str) -> Path:
    return _uploads_dir() / f"{_safe_upload_id(upload_id)}.part"


def _read_meta(upload_id: str) -> dict | None:
    p = _meta_path(upload_id)
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _write_meta(upload_id: str, meta: dict) -> None:
    _meta_path(upload_id).write_text(json.dumps(meta), encoding="utf-8")


def _insert_asset_row(
    db: Session, *, asset_id: str, original_name: str, stored_name: str,
    storage_key: str, mime_type: str, suffix: str, total_bytes: int,
    sha256_hex: str, user_id: str, section_id: str | None,
    category_id: str | None, subcategory_id: str | None,
    office_file_id: str | None = None, pertains_to_type: str | None = None,
    pertains_to_name_snapshot: str | None = None,
    pertains_to_rank_snapshot: str | None = None,
    pertains_to_org_snapshot: str | None = None,
) -> None:
    db.execute(text("""
        INSERT INTO public.document_assets (
            id, original_filename, stored_filename, storage_key, mime_type,
            extension, size_bytes, sha256_hash, asset_kind, parent_asset_id,
            created_by_user_id, created_at, malware_scan_status,
            integrity_status, source_type, section_id, category_id,
            subcategory_id, os_document_id, chunk_count, office_file_id,
            pertains_to_type, pertains_to_name_snapshot, pertains_to_rank_snapshot,
            pertains_to_org_snapshot
        ) VALUES (
            :id, :original_filename, :stored_filename, :storage_key, :mime_type,
            :extension, :size_bytes, :sha256_hash, :asset_kind, NULL,
            :created_by_user_id, :created_at, :malware_scan_status,
            :integrity_status, :source_type, :section_id, :category_id,
            :subcategory_id, NULL, 0, :office_file_id, :pertains_to_type,
            :pertains_to_name_snapshot, :pertains_to_rank_snapshot, :pertains_to_org_snapshot
        )
    """), {
        "id": asset_id,
        "original_filename": original_name[:255],
        "stored_filename": stored_name,
        "storage_key": storage_key,
        "mime_type": mime_type,
        "extension": suffix,
        "size_bytes": total_bytes,
        "sha256_hash": sha256_hex,
        "asset_kind": "DOCUMENT",
        "created_by_user_id": user_id,
        "created_at": datetime.now(UTC),
        "malware_scan_status": "PENDING",
        "integrity_status": "HASH_VERIFIED",
        "source_type": "DIRECT_UPLOAD",
        "section_id": section_id,
        "category_id": category_id,
        "subcategory_id": subcategory_id,
        "office_file_id": office_file_id,
        "pertains_to_type": pertains_to_type,
        "pertains_to_name_snapshot": pertains_to_name_snapshot,
        "pertains_to_rank_snapshot": pertains_to_rank_snapshot,
        "pertains_to_org_snapshot": pertains_to_org_snapshot,
    })


@router.get("")
def list_documents(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    if _is_admin(db, user.id):
        rows = db.execute(_asset_select("")).mappings().all()
    else:
        rows = db.execute(
            _asset_select("WHERE da.created_by_user_id = :user_id"),
            {"user_id": str(user.id)},
        ).mappings().all()
    return [_asset_view(row) for row in rows]


@router.get("/{document_id}")
def get_document(
    document_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    is_admin = _is_admin(db, user.id)
    row = db.execute(
        _asset_select("WHERE da.id::text = :asset_id"),
        {"asset_id": document_id},
    ).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Document asset not found.")
    if not is_admin and str(row["created_by_user_id"]) != str(user.id):
        raise HTTPException(status_code=403, detail="You cannot access this document asset.")
    return _asset_view(row)


@router.get("/{document_id}/file")
def get_document_file(
    document_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    inline: bool = False,
):
    """Serve a directly uploaded document for inline preview or download."""
    is_admin = _is_admin(db, user.id)
    row = db.execute(text("""
        SELECT original_filename, storage_key, mime_type, created_by_user_id
        FROM public.document_assets
        WHERE id::text = :asset_id
    """), {"asset_id": document_id}).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Document asset not found.")
    if not is_admin and str(row["created_by_user_id"]) != str(user.id):
        raise HTTPException(status_code=403, detail="You cannot access this document asset.")

    vault_root = Path(settings.vault_root)
    if not vault_root.is_absolute():
        vault_root = (Path.cwd() / vault_root).resolve()
    else:
        vault_root = vault_root.resolve()
    file_path = (vault_root / str(row["storage_key"])).resolve()
    try:
        file_path.relative_to(vault_root)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid document storage path.") from None
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="File missing from vault.")

    return FileResponse(
        path=file_path,
        media_type=row["mime_type"] or "application/octet-stream",
        filename=row["original_filename"],
        content_disposition_type="inline" if inline else "attachment",
    )


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_document(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    background_tasks: BackgroundTasks,
    file: Annotated[UploadFile, File(...)],
    registry_number: str = Form(default="", max_length=100),
    title: str = Form(default="", max_length=500),
    description: str | None = Form(default=None, max_length=10000),
    classification: str = Form(default="internal"),
    section_id: str | None = Form(default=None),
    category_id: str | None = Form(default=None),
    subcategory_id: str | None = Form(default=None),
    office_file_id: str | None = Form(default=None),
):
    if not _is_admin(db, user.id):
        raise HTTPException(status_code=403, detail="System administrator access is required for uploads.")

    linked_file = None
    if office_file_id:
        linked_file = db.execute(text("""
            SELECT id::text AS id, section_id::text AS section_id,
                   subject_category_id::text AS category_id, subcategory_id::text AS subcategory_id,
                   pertains_to_type, pertains_to_name_snapshot,
                   pertains_to_rank_snapshot, pertains_to_org_snapshot
            FROM public.office_files WHERE id::text=:id AND file_status='ACTIVE'
        """), {"id": office_file_id}).mappings().first()
        if not linked_file:
            raise HTTPException(status_code=422, detail="Selected Office File was not found or is inactive.")
        office_file_id = linked_file["id"]
        section_id, category_id, subcategory_id = linked_file["section_id"], linked_file["category_id"], linked_file["subcategory_id"]

    original_name = (file.filename or "document").replace("\\", "/").split("/")[-1].strip()
    suffix = Path(original_name).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=415, detail=f"Only {', '.join(ALLOWED_EXTENSIONS)} files are accepted.")

    vault_root = Path(settings.vault_root)
    if not vault_root.is_absolute():
        vault_root = (Path.cwd() / vault_root).resolve()
    asset_dir = vault_root / "documents"
    temp_path = None
    final_path = None
    asset_id = str(uuid4())
    stored_name = f"{asset_id}{suffix}"
    storage_key = f"documents/{stored_name}"
    total_bytes = 0
    digest = hashlib.sha256()
    prefix = bytearray()

    try:
        asset_dir.mkdir(parents=True, exist_ok=True)
        temp_path = asset_dir / f".{asset_id}.uploading"
        with temp_path.open("xb") as target:
            while True:
                chunk = await file.read(CHUNK_SIZE)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail="Maximum upload size is 2GB.")
                if len(prefix) < 1024:
                    prefix.extend(chunk[:1024 - len(prefix)])
                digest.update(chunk)
                target.write(chunk)

        if total_bytes == 0:
            raise HTTPException(status_code=422, detail="The uploaded file is empty.")
        
        image_signatures = {
            ".png": lambda data: data.startswith(b"\x89PNG\r\n\x1a\n"),
            ".jpg": lambda data: data.startswith(b"\xff\xd8\xff"),
            ".jpeg": lambda data: data.startswith(b"\xff\xd8\xff"),
            ".tif": lambda data: data.startswith((b"II*\x00", b"MM\x00*")),
            ".tiff": lambda data: data.startswith((b"II*\x00", b"MM\x00*")),
            ".bmp": lambda data: data.startswith(b"BM"),
        }
        if suffix == ".pdf" and not prefix.startswith(b"%PDF-"):
            raise HTTPException(status_code=415, detail="The file is not a valid PDF.")
        if suffix in image_signatures and not image_signatures[suffix](bytes(prefix)):
            raise HTTPException(status_code=415, detail="The uploaded image signature does not match its extension.")
        if suffix == ".docx":
            try:
                with zipfile.ZipFile(temp_path) as archive:
                    names = set(archive.namelist())
                    if "[Content_Types].xml" not in names or "word/document.xml" not in names or archive.testzip() is not None:
                        raise ValueError("Invalid DOCX structure")
            except (zipfile.BadZipFile, OSError, ValueError):
                raise HTTPException(status_code=415, detail="The file is not a valid DOCX.")

        final_path = asset_dir / stored_name
        temp_path.replace(final_path)
        
        now = datetime.now(UTC)
        _insert_asset_row(
            db, asset_id=asset_id, original_name=original_name,
            stored_name=stored_name, storage_key=storage_key,
            mime_type=file.content_type or _guess_mime_type(suffix),
            suffix=suffix, total_bytes=total_bytes, sha256_hex=digest.hexdigest(),
            user_id=str(user.id), section_id=section_id,
            category_id=category_id, subcategory_id=subcategory_id,
            office_file_id=office_file_id,
            pertains_to_type=linked_file["pertains_to_type"] if linked_file else None,
            pertains_to_name_snapshot=linked_file["pertains_to_name_snapshot"] if linked_file else None,
            pertains_to_rank_snapshot=linked_file["pertains_to_rank_snapshot"] if linked_file else None,
            pertains_to_org_snapshot=linked_file["pertains_to_org_snapshot"] if linked_file else None,
        )
        db.commit()
        background_tasks.add_task(process_asset, asset_id)
        
        return {
            "id": asset_id,
            "registry_number": asset_id,
            "title": title or original_name[:255],
            "description": description,
            "classification": classification,
            "status": "PENDING",
            "ocr_status": "PENDING",
            "created_at": now.isoformat(),
            "updated_at": now.isoformat(),
            "current_version_id": None,
            "original_filename": original_name[:255],
            "size_bytes": total_bytes,
            "mime_type": file.content_type or _guess_mime_type(suffix),
            "integrity_status": "HASH_VERIFIED",
            "section_id": section_id,
            "category_id": category_id,
            "subcategory_id": subcategory_id,
            "office_file_id": office_file_id,
            "pertains_to_type": linked_file["pertains_to_type"] if linked_file else None,
            "pertains_to_name": linked_file["pertains_to_name_snapshot"] if linked_file else None,
            "os_document_id": None,
            "chunk_count": 0,
        }
    except HTTPException:
        db.rollback()
        if temp_path:
            temp_path.unlink(missing_ok=True)
        if final_path:
            final_path.unlink(missing_ok=True)
        raise
    except IntegrityError as exc:
        db.rollback()
        if temp_path:
            temp_path.unlink(missing_ok=True)
        if final_path:
            final_path.unlink(missing_ok=True)
        raise HTTPException(status_code=409, detail="A database constraint prevented this upload.") from exc
    except SQLAlchemyError as exc:
        db.rollback()
        if temp_path:
            temp_path.unlink(missing_ok=True)
        if final_path:
            final_path.unlink(missing_ok=True)
        raise HTTPException(status_code=503, detail="Document metadata could not be saved.") from exc
    except Exception as exc:
        db.rollback()
        if temp_path:
            temp_path.unlink(missing_ok=True)
        if final_path:
            final_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"Document upload failed: {exc!s}") from exc
    finally:
        await file.close()


@router.post("/{document_id}/reindex")
def reindex_document(
    document_id: str,
    background_tasks: BackgroundTasks,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    row = db.execute(text(
        "SELECT created_by_user_id FROM public.document_assets WHERE id::text = :id"
    ), {"id": document_id}).mappings().first()
    
    if row is None:
        raise HTTPException(status_code=404, detail="Document asset not found.")
    if not _is_admin(db, user.id) and row["created_by_user_id"] != str(user.id):
        raise HTTPException(status_code=403, detail="You cannot reindex this document asset.")
    
    background_tasks.add_task(process_asset, document_id)
    return {"id": document_id, "reindex": "queued"}

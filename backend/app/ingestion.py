"""Document ingestion API using the shared OpenSearch service."""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.current_user import get_current_user, get_db
from app.services.extraction import SUPPORTED_EXTENSIONS, extract_document_metadata, extract_text
from app.services.indexing_worker import process_asset
from app.services.opensearch_service import (
    chunk_text,
    ensure_indexes,
    get_client,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/ingestion", tags=["Document Ingestion"])

MAX_SIZE = 200 * 1024 * 1024
ALLOWED_CONTEXT_TYPES = {"DAK", "TASK", "TASK_NOTE", "OFFICE_NOTE", "DRAFT_VERSION", "DIRECT_UPLOAD"}


def _user_role(db: Session, user) -> str:
    return str(
        db.execute(
            text("SELECT role FROM public.users WHERE id = :uid"),
            {"uid": user.id},
        ).scalar() or ""
    ).strip().lower()


def _is_admin_role(role: str) -> bool:
    return role.strip().lower() in {"admin", "system_admin", "super_admin"}


def _is_admin_user(db: Session, user) -> bool:
    return bool(db.execute(
        text("""
            SELECT EXISTS (
                SELECT 1 FROM public.users
                WHERE id = :uid AND is_active = TRUE
                  AND lower(role) IN ('admin', 'system_admin', 'super_admin')
            ) OR EXISTS (
                SELECT 1 FROM public.user_roles ur
                JOIN public.app_roles r ON r.id = ur.role_id AND r.is_active = TRUE
                WHERE ur.user_id = :uid
                  AND upper(r.role_code) IN ('ADMIN', 'SYSTEM_ADMIN', 'SUPER_ADMIN')
            )
        """),
        {"uid": user.id},
    ).scalar_one())


def _task_context(db: Session, task_id: str, user) -> dict:
    task = db.execute(
        text("""
            SELECT t.id, t.receipt_id, t.assigned_to_user_id,
                   t.assigned_by_user_id, t.status, COALESCE(t.office_file_id, dr.office_file_id) AS office_file_id,
                   dr.section_id, dr.category_id, dr.subcategory_id
            FROM public.work_tasks t
            LEFT JOIN public.document_receipts dr
              ON dr.id::text = t.receipt_id::text
            WHERE t.id = CAST(:task_id AS uuid)
        """),
        {"task_id": task_id},
    ).mappings().first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    if not _is_admin_user(db, user) and str(user.id) != str(task["assigned_to_user_id"]):
        raise HTTPException(status_code=403, detail="You cannot attach files to this task.")
    return dict(task)


def _ensure_task_accepts_upload(task: dict, db: Session, user) -> None:
    status = str(task.get("status") or "").upper()
    if status in {"APPROVED", "CLOSED", "REJECTED"}:
        raise HTTPException(status_code=409, detail="Task is finalized; new attachments are not accepted.")
    if status == "SUBMITTED" and not _is_admin_user(db, user):
        raise HTTPException(
            status_code=409,
            detail="The task is under review; employee uploads are paused until the task is returned.",
        )


def _resolve_document_classification(db: Session, receipt_id: str | None, section_id: str | None) -> dict:
    """Resolve unique active repository categories by exact DAK subject names."""
    empty = {"category_id": None, "subcategory_id": None, "dak_category_id": None,
             "dak_category_name": None, "dak_subcategory_id": None, "dak_subcategory_name": None}
    if not receipt_id:
        return empty
    row = db.execute(text("""
        SELECT dr.category_id::text AS dak_category_id, sc.category_name AS dak_category_name,
               dr.subcategory_id::text AS dak_subcategory_id, ss.subcategory_name AS dak_subcategory_name,
               (SELECT dc.id FROM public.document_categories dc
                WHERE dc.is_active = TRUE
                  AND lower(trim(dc.category_name)) = lower(trim(sc.category_name))
                ORDER BY dc.id LIMIT 1) AS matched_category_id,
               (SELECT COUNT(*) FROM public.document_categories dc
                WHERE dc.is_active = TRUE
                  AND lower(trim(dc.category_name)) = lower(trim(sc.category_name))
) AS category_match_count
        FROM public.document_receipts dr
        LEFT JOIN public.subject_categories sc ON sc.id = dr.category_id
        LEFT JOIN public.subject_subcategories ss ON ss.id = dr.subcategory_id
        WHERE dr.id::text = :receipt_id
    """), {"receipt_id": receipt_id}).mappings().first()
    if not row:
        return empty
    doc_category_id = str(row["matched_category_id"]) if row["category_match_count"] == 1 and row["matched_category_id"] else None
    doc_subcategory_id = None
    if doc_category_id and row["dak_subcategory_name"]:
        sub = db.execute(text("""
            SELECT MIN(ds.id) AS matched_id, COUNT(*) AS match_count
            FROM public.document_subcategories ds
            WHERE ds.is_active = TRUE AND ds.category_id = :category_id
              AND lower(trim(ds.subcategory_name)) = lower(trim(:subcategory_name))
        """), {"category_id": doc_category_id, "subcategory_name": row["dak_subcategory_name"]}).mappings().one()
        if sub["match_count"] == 1 and sub["matched_id"]:
            doc_subcategory_id = str(sub["matched_id"])
    return {"category_id": doc_category_id, "subcategory_id": doc_subcategory_id,
            "dak_category_id": row["dak_category_id"], "dak_category_name": row["dak_category_name"],
            "dak_subcategory_id": row["dak_subcategory_id"], "dak_subcategory_name": row["dak_subcategory_name"]}


def _upload_dir() -> Path:
    root = Path(settings.vault_root)
    if not root.is_absolute():
        root = (Path.cwd() / root).resolve()

    directory = root / "ingestion"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _index_in_opensearch(
    *,
    asset_id: str,
    filename: str,
    mime_type: str,
    file_path: Path,
    file_size: int,
    user_id: str,
    context_type: str,
    context_id: str | None,
    office_file_id: str | None = None,
    pertains_to_type: str | None = None,
    pertains_to_name: str | None = None,
    pertains_to_rank: str | None = None,
    pertains_to_organization: str | None = None,
    receipt_id: str | None = None,
    task_id: str | None = None,
    section_id: str | None = None,
    category_id: str | None = None,
    subcategory_id: str | None = None,
    dak_category_id: str | None = None,
    dak_category_name: str | None = None,
    dak_subcategory_id: str | None = None,
    dak_subcategory_name: str | None = None,
    retention_type: str = "TEMP",
    attachment_role: str = "SUPPORTING",
) -> int:
    """Extract, enrich and index the document and searchable text chunks."""
    ensure_indexes()

    extracted_text = extract_text(file_path)
    chunks = chunk_text(extracted_text)
    extracted_metadata = extract_document_metadata(file_path)

    client = get_client()

    client.index(
        index=settings.opensearch_index_documents,
        id=asset_id,
        body={
            "document_id": asset_id,
            "title": filename,
            "content": extracted_text,
            "document_type": context_type,
            "context_type": context_type,
            "context_id": context_id,
            "office_file_id": office_file_id,
            "pertains_to_type": pertains_to_type,
            "pertains_to_name": pertains_to_name,
            "pertains_to_rank": pertains_to_rank,
            "pertains_to_organization": pertains_to_organization,
            "receipt_id": receipt_id,
            "task_id": task_id,
            "section_id": section_id,
            "category_id": category_id,
            "subcategory_id": subcategory_id,
            "dak_category_id": dak_category_id,
            "dak_category_name": dak_category_name,
            "dak_subcategory_id": dak_subcategory_id,
            "dak_subcategory_name": dak_subcategory_name,
            "retention_type": retention_type,
            "attachment_role": attachment_role,
            "extracted_metadata": extracted_metadata,
            "metadata_is_verified": False,
            "mime_type": mime_type,
            "file_extension": file_path.suffix.lower(),
            "file_size_bytes": file_size,
            "uploaded_by": user_id,
            "chunk_count": len(chunks),
        },
        refresh=False,
    )

    for index, chunk in enumerate(chunks):
        client.index(
            index=settings.opensearch_index_chunks,
            id=f"{asset_id}_chunk_{index}",
            body={
                "document_id": asset_id,
                "chunk_index": index,
                "chunk_text": chunk,
                "title": filename,
                "mime_type": mime_type,
                "document_type": context_type,
                "context_type": context_type,
                "context_id": context_id,
                "receipt_id": receipt_id,
                "task_id": task_id,
                "office_file_id": office_file_id,
                "pertains_to_type": pertains_to_type,
                "pertains_to_name": pertains_to_name,
                "pertains_to_rank": pertains_to_rank,
                "pertains_to_organization": pertains_to_organization,
                "section_id": section_id,
                "category_id": category_id,
                "subcategory_id": subcategory_id,
                "dak_category_id": dak_category_id,
                "dak_category_name": dak_category_name,
                "dak_subcategory_id": dak_subcategory_id,
                "dak_subcategory_name": dak_subcategory_name,
                "retention_type": retention_type,
            },
            refresh=False,
        )

    client.indices.refresh(index=settings.opensearch_index_documents)
    if chunks:
        client.indices.refresh(index=settings.opensearch_index_chunks)

    return len(chunks)


@router.post("/upload-and-index")
async def upload_and_index(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    context_type: str = Form(...),
    context_id: str = Form(...),
    retention_type: str = Form("TEMP"),
    index_in_search: bool = Form(True),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Save a file and its task/DAK attachment link, then extract and index it.
    TEMP remains TEMP through submit/approve; closure is a separate action.
    """
    context_type = context_type.strip().upper()
    retention_type = retention_type.strip().upper()
    raw_context_id = context_id.strip()
    normalized_context_id = None if raw_context_id.upper() in {"", "NONE", "NULL"} else raw_context_id

    if retention_type not in {"TEMP", "PERM"}:
        raise HTTPException(status_code=422, detail="retention_type must be TEMP or PERM.")
    if not index_in_search and context_type != "TASK":
        raise HTTPException(status_code=422, detail="Search indexing can only be disabled for task attachments.")
    if context_type not in ALLOWED_CONTEXT_TYPES:
        raise HTTPException(status_code=422, detail="Invalid context_type. Use DAK, TASK, TASK_NOTE, OFFICE_NOTE, DRAFT_VERSION, or DIRECT_UPLOAD.")
    if context_type in {"DAK", "TASK", "TASK_NOTE", "OFFICE_NOTE", "DRAFT_VERSION"} and not normalized_context_id:
        raise HTTPException(status_code=422, detail=f"context_id is required for {context_type} uploads.")

    task_id_for_attachment = None
    note_id_for_attachment = None
    note_version_id_for_attachment = None
    draft_id_for_attachment = None
    draft_version_id_for_attachment = None
    receipt_id_for_attachment = None
    office_file_id = None
    pertains_to_type = None
    pertains_to_name = None
    pertains_to_rank = None
    pertains_to_organization = None
    section_id = None
    category_id = None
    subcategory_id = None

    if context_type == "DAK":
        try:
            normalized_context_id = str(UUID(normalized_context_id))
        except (ValueError, TypeError):
            raise HTTPException(status_code=422, detail="DAK context_id must be a valid receipt UUID.") from None
        receipt = db.execute(
            text("""
                SELECT dr.id, dr.office_file_id, f.pertains_to_type,
                       f.pertains_to_name_snapshot, f.pertains_to_rank_snapshot,
                       f.pertains_to_org_snapshot
                FROM public.document_receipts dr
                LEFT JOIN public.office_files f ON f.id::text = dr.office_file_id::text
                WHERE dr.id::text = :receipt_id
            """),
            {"receipt_id": normalized_context_id},
        ).mappings().first()
        if not receipt:
            raise HTTPException(status_code=404, detail="DAK receipt not found.")
        if not _is_admin_user(db, user):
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
                {"receipt_id": normalized_context_id, "uid": str(user.id)},
            ).first()
            if not assigned:
                raise HTTPException(status_code=403, detail="This DAK is not assigned to your account.")
        receipt_id_for_attachment = normalized_context_id
        office_file_id = str(receipt["office_file_id"]) if receipt["office_file_id"] else None
        pertains_to_type = receipt["pertains_to_type"]
        pertains_to_name = receipt["pertains_to_name_snapshot"]
        pertains_to_rank = receipt["pertains_to_rank_snapshot"]
        pertains_to_organization = receipt["pertains_to_org_snapshot"]
        master = db.execute(
            text("SELECT section_id, category_id, subcategory_id FROM public.document_receipts WHERE id::text = :receipt_id"),
            {"receipt_id": normalized_context_id},
        ).mappings().first()
        if master:
            section_id = str(master["section_id"]) if master["section_id"] else None
            # DAK subject-category IDs are not repository-category IDs; resolve below.

    elif context_type == "TASK":
        try:
            normalized_context_id = str(UUID(normalized_context_id))
        except (ValueError, TypeError):
            raise HTTPException(status_code=422, detail="TASK context_id must be a valid task UUID.") from None
        task = _task_context(db, normalized_context_id, user)
        _ensure_task_accepts_upload(task, db, user)
        task_id_for_attachment = normalized_context_id
        receipt_id_for_attachment = str(task["receipt_id"]) if task.get("receipt_id") else None
        office_file_id = str(task["office_file_id"]) if task.get("office_file_id") else None
        section_id = str(task["section_id"]) if task.get("section_id") else None
        category_id = str(task["category_id"]) if task.get("category_id") else None
        subcategory_id = str(task["subcategory_id"]) if task.get("subcategory_id") else None

    elif context_type == "DRAFT_VERSION":
        try:
            normalized_context_id = str(UUID(normalized_context_id))
        except (ValueError, TypeError):
            raise HTTPException(status_code=422, detail="DRAFT_VERSION context_id must be a valid version UUID.") from None
        version = db.execute(text("""
            SELECT dv.id::text AS id, dv.draft_id::text AS draft_id,
                   dv.is_immutable, d.draft_status, d.office_file_id::text AS office_file_id,
                   d.section_id::text AS section_id, d.category_id::text AS category_id,
                   d.subcategory_id::text AS subcategory_id,
                   d.created_by_user_id::text AS created_by_user_id
            FROM public.draft_versions dv
            JOIN public.drafts d ON d.id::text=dv.draft_id::text
            WHERE dv.id::text=:vid
        """), {"vid": normalized_context_id}).mappings().first()
        if not version:
            raise HTTPException(status_code=404, detail="Draft version not found.")
        if version["draft_status"] not in {"DRAFT", "WORKING"} or version["is_immutable"]:
            raise HTTPException(status_code=409, detail="Attachments can only be added to the current working draft version.")
        if not _is_admin_user(db, user):
            can_update_drafts = db.execute(text("""
                SELECT 1
                FROM public.user_roles ur
                JOIN public.app_roles r ON r.id=ur.role_id AND r.is_active=true
                JOIN public.role_permissions rp ON rp.role_id=r.id
                JOIN public.app_permissions p ON p.id=rp.permission_id AND p.is_active=true
                WHERE ur.user_id::text=:uid AND p.permission_code='drafts.update'
                LIMIT 1
            """), {"uid": str(user.id)}).scalar()
            if not can_update_drafts:
                raise HTTPException(status_code=403, detail="Missing permission: drafts.update.")
        draft_id_for_attachment = str(version["draft_id"])
        draft_version_id_for_attachment = normalized_context_id
        office_file_id = str(version["office_file_id"])
        section_id = str(version["section_id"]) if version["section_id"] else None
        category_id = str(version["category_id"]) if version["category_id"] else None
        subcategory_id = str(version["subcategory_id"]) if version["subcategory_id"] else None

    elif context_type == "OFFICE_NOTE":
        try:
            normalized_context_id = str(UUID(normalized_context_id))
        except (ValueError, TypeError):
            raise HTTPException(status_code=422, detail="OFFICE_NOTE context_id must be a valid note UUID.") from None
        note = db.execute(text("""
            SELECT id::text AS id, office_file_id, current_version_id,
                   note_status, created_by_user_id
            FROM public.office_notes
            WHERE id::text=:nid
        """), {"nid": normalized_context_id}).mappings().first()
        if not note:
            raise HTTPException(status_code=404, detail="Office Note not found.")
        if str(note["note_status"]).upper() != "WORKING":
            raise HTTPException(status_code=409, detail="Attachments can only be added to a working Yellow Note.")
        if not _is_admin_user(db, user):
            can_create_notes = db.execute(text("""
                SELECT 1
                FROM public.user_roles ur
                JOIN public.app_roles r ON r.id=ur.role_id AND r.is_active=true
                JOIN public.role_permissions rp ON rp.role_id=r.id
                JOIN public.app_permissions p ON p.id=rp.permission_id AND p.is_active=true
                WHERE ur.user_id::text=:uid AND p.permission_code='notes.create'
                LIMIT 1
            """), {"uid": str(user.id)}).scalar()
            if not can_create_notes:
                raise HTTPException(status_code=403, detail="Missing permission: notes.create.")
        note_id_for_attachment = normalized_context_id
        note_version_id_for_attachment = str(note["current_version_id"]) if note["current_version_id"] else None
        office_file_id = str(note["office_file_id"])
        section_id = db.execute(text("""
            SELECT section_id::text FROM public.office_files WHERE id::text=:fid
        """), {"fid": office_file_id}).scalar()

    elif context_type == "TASK_NOTE":
        try:
            normalized_context_id = str(UUID(normalized_context_id))
        except (ValueError, TypeError):
            raise HTTPException(status_code=422, detail="TASK_NOTE context_id must be a valid note UUID.") from None
        note = db.execute(
            text("SELECT id, task_id FROM public.work_task_notes WHERE id = CAST(:note_id AS uuid)"),
            {"note_id": normalized_context_id},
        ).mappings().first()
        if not note:
            raise HTTPException(status_code=404, detail="Task note not found.")
        task_id_for_attachment = str(note["task_id"])
        task = _task_context(db, task_id_for_attachment, user)
        _ensure_task_accepts_upload(task, db, user)
        note_id_for_attachment = normalized_context_id
        receipt_id_for_attachment = str(task["receipt_id"]) if task.get("receipt_id") else None
        office_file_id = str(task["office_file_id"]) if task.get("office_file_id") else None
        section_id = str(task["section_id"]) if task.get("section_id") else None
        category_id = str(task["category_id"]) if task.get("category_id") else None
        subcategory_id = str(task["subcategory_id"]) if task.get("subcategory_id") else None

    if office_file_id and not pertains_to_name:
        linked_identity = db.execute(text("""
            SELECT pertains_to_type, pertains_to_name_snapshot,
                   pertains_to_rank_snapshot, pertains_to_org_snapshot
            FROM public.office_files WHERE id::text=:id
        """), {"id": office_file_id}).mappings().first()
        if linked_identity:
            pertains_to_type = linked_identity["pertains_to_type"]
            pertains_to_name = linked_identity["pertains_to_name_snapshot"]
            pertains_to_rank = linked_identity["pertains_to_rank_snapshot"]
            pertains_to_organization = linked_identity["pertains_to_org_snapshot"]

    classification = _resolve_document_classification(db, receipt_id_for_attachment, section_id)
    category_id = classification["category_id"]
    subcategory_id = classification["subcategory_id"]
    dak_category_id = classification["dak_category_id"]
    dak_category_name = classification["dak_category_name"]
    dak_subcategory_id = classification["dak_subcategory_id"]
    dak_subcategory_name = classification["dak_subcategory_name"]

    original_name = (file.filename or "document").replace("\\\\", "/").split("/")[-1] or "document"
    extension = Path(original_name).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file format. Supported formats: {', '.join(sorted(SUPPORTED_EXTENSIONS))}.",
        )
    asset_id = str(uuid4())
    stored_filename = f"{asset_id}{extension}"
    file_path = _upload_dir() / stored_filename
    contents = await file.read(MAX_SIZE + 1)
    await file.close()

    if not contents:
        raise HTTPException(status_code=422, detail="The uploaded file is empty.")
    if len(contents) > MAX_SIZE:
        raise HTTPException(status_code=413, detail="File exceeds the 200MB limit.")

    mime_type = file.content_type or "application/octet-stream"
    sha256_hex = hashlib.sha256(contents).hexdigest()
    user_id = str(user.id)

    try:
        file_path.write_bytes(contents)
        db.execute(
            text("""
                INSERT INTO public.central_documents
                (
                    id, original_filename, system_filename, file_path,
                    mime_type, file_size_bytes, context_type, context_id,
                    uploaded_by_user_id, es_index_status, created_at, updated_at,
                    office_file_id, retention_type, attachment_role, index_in_search,
                    sha256_hash, file_extension, section_id, category_id, subcategory_id
                )
                VALUES
                (
                    CAST(:id AS uuid), :original_name, :stored_name, :file_path,
                    :mime_type, :file_size, :context_type, :context_id,
                    CAST(:user_id AS uuid), 'PENDING', now(), now(),
                    CAST(:office_file_id AS uuid), :retention_type, 'SUPPORTING', :index_in_search,
                    :sha256, :extension, CAST(:section_id AS text), CAST(:category_id AS uuid),
                    CAST(:subcategory_id AS uuid)
                )
            """),
            {
                "id": asset_id, "original_name": original_name[:255],
                "stored_name": stored_filename, "file_path": str(file_path),
                "mime_type": mime_type, "file_size": len(contents),
                "context_type": context_type, "context_id": normalized_context_id,
                "user_id": user_id, "office_file_id": office_file_id,
                "retention_type": retention_type, "index_in_search": index_in_search, "sha256": sha256_hex,
                "extension": extension, "section_id": section_id,
                "category_id": category_id, "subcategory_id": subcategory_id,
            },
        )

        # task_attachments.document_asset_id references document_assets.id.
        # Keep the same UUID across central_documents and document_assets.
        db.execute(
            text("""
                INSERT INTO public.document_assets
                (
                    id, original_filename, stored_filename, storage_key,
                    mime_type, extension, size_bytes, sha256_hash,
                    asset_kind, parent_asset_id, created_by_user_id, created_at,
                    malware_scan_status, integrity_status, source_type,
                    section_id, category_id, subcategory_id,
                    es_document_id, chunk_count, ocr_status,
                    office_file_id, pertains_to_type, pertains_to_name_snapshot,
                    pertains_to_rank_snapshot, pertains_to_org_snapshot
                )
                VALUES
                (
                    :id, :original_name, :stored_name, :storage_key,
                    :mime_type, :extension, :file_size, :sha256,
                    'DOCUMENT', NULL, :user_id, now(),
                    'PENDING', 'HASH_VERIFIED', :source_type,
                    :section_id, :category_id, :subcategory_id,
                    :es_document_id, 0, 'PENDING',
                    :office_file_id, :pertains_to_type, :pertains_to_name,
                    :pertains_to_rank, :pertains_to_organization
                )
            """),
            {
                "id": asset_id,
                "original_name": original_name[:255],
                "stored_name": stored_filename,
                "storage_key": str(file_path),
                "mime_type": mime_type,
                "extension": extension or None,
                "file_size": len(contents),
                "sha256": sha256_hex,
                "user_id": user_id,
                "source_type": context_type,
                "section_id": section_id,
                "category_id": category_id,
                "subcategory_id": subcategory_id,
                "es_document_id": asset_id,
                "office_file_id": office_file_id,
                "pertains_to_type": pertains_to_type,
                "pertains_to_name": pertains_to_name,
                "pertains_to_rank": pertains_to_rank,
                "pertains_to_organization": pertains_to_organization,
            },
        )

        if context_type in {"DAK", "TASK", "TASK_NOTE"} and receipt_id_for_attachment:
            db.execute(
                text("""
                    INSERT INTO public.receipt_attachments
                    (
                        id, receipt_id, original_filename, stored_filename, storage_key,
                        mime_type, file_extension, file_size_bytes, sha256_hash,
                        attachment_role, is_primary, uploaded_by_user_id, uploaded_at,
                        scan_status, ocr_status, integrity_status
                    )
                    VALUES
                    (
                        :id, :receipt_id, :original_name, :stored_name, :storage_key,
                        :mime_type, :extension, :file_size, :sha256,
                        'SUPPORTING', FALSE, :user_id, now(),
                        'PENDING', 'PENDING', 'HASH_VERIFIED'
                    )
                """),
                {
                    "id": str(uuid4()), "receipt_id": receipt_id_for_attachment,
                    "original_name": original_name[:255], "stored_name": stored_filename,
                    "storage_key": str(file_path), "mime_type": mime_type,
                    "extension": extension, "file_size": len(contents),
                    "sha256": sha256_hex, "user_id": user_id,
                },
            )
        if context_type == "DRAFT_VERSION":
            next_order = db.execute(text("""
                SELECT COALESCE(MAX(display_order), 0) + 1
                FROM public.draft_version_attachments WHERE draft_version_id::text=:vid
            """), {"vid": draft_version_id_for_attachment}).scalar()
            db.execute(text("""
                INSERT INTO public.draft_version_attachments
                    (draft_id, draft_version_id, document_asset_id, attachment_role,
                     display_order, description, uploaded_by_user_id, uploaded_at, is_required)
                VALUES
                    (:did, :vid, :asset_id, 'SUPPORTING', :display_order,
                     :description, :uid, now(), false)
            """), {
                "did": draft_id_for_attachment,
                "vid": draft_version_id_for_attachment,
                "asset_id": asset_id,
                "display_order": int(next_order or 1),
                "description": original_name[:500],
                "uid": user_id,
            })

        if context_type == "OFFICE_NOTE":
            next_order = db.execute(text("""
                SELECT COALESCE(MAX(display_order), 0) + 1
                FROM public.note_attachments WHERE note_id::text=:nid
            """), {"nid": note_id_for_attachment}).scalar()
            db.execute(text("""
                INSERT INTO public.note_attachments
                    (note_id, note_version_id, document_asset_id, attachment_role,
                     display_order, description, uploaded_by_user_id, uploaded_at, is_required)
                VALUES
                    (:nid, :vid, :asset_id, 'SUPPORTING', :display_order,
                     :description, :uid, now(), false)
            """), {
                "nid": note_id_for_attachment,
                "vid": note_version_id_for_attachment,
                "asset_id": asset_id,
                "display_order": int(next_order or 1),
                "description": original_name[:500],
                "uid": user_id,
            })

        if context_type in {"TASK", "TASK_NOTE"}:
            db.execute(
                text("""
                    INSERT INTO public.task_attachments
                        (id, task_id, note_id, document_asset_id, attachment_category, created_at)
                    VALUES
                        (CAST(:id AS uuid), CAST(:task_id AS uuid),
                         CAST(:note_id AS uuid), :asset_id, :attachment_category, now())
                """),
                {
                    "id": str(uuid4()), "task_id": task_id_for_attachment,
                    "note_id": note_id_for_attachment, "asset_id": asset_id,
                    "attachment_category": (
                        "ADMIN_TASK" if context_type == "TASK" and _is_admin_user(db, user)
                        else "EMPLOYEE_WORK"
                    ),
                },
            )
        db.commit()

    except Exception as exc:
        db.rollback()
        logger.exception(
            "INGESTION DATABASE SAVE FAILED asset_id=%s context_type=%s context_id=%s",
            asset_id, context_type, normalized_context_id,
        )
        file_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=500,
            detail=f"Document metadata or attachment could not be saved ({type(exc).__name__}). Check backend log.",
        ) from exc

    # Upload persistence and attachment links are committed before indexing.
    # Queue the same streaming worker used by the Documents page so large files
    # do not block the upload request and all formats share one status pipeline.
    background_tasks.add_task(process_asset, asset_id)
    return {
        "status": "queued",
        "asset_id": asset_id,
        "chunks_indexed": 0,
        "retention_type": retention_type,
        "index_in_search": index_in_search,
        "task_id": task_id_for_attachment,
        "receipt_id": receipt_id_for_attachment,
        "office_file_id": office_file_id,
        "message": "File saved. Text extraction and indexing have been queued.",
    }


@router.post("/repair-dak-index")
def repair_dak_index(
    background_tasks: BackgroundTasks,
    apply: bool = Query(False, description="Set true only after reviewing the dry-run candidate list."),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """Preview or reindex existing DAK-linked assets without uploading files again."""
    if not _is_admin_user(db, user):
        raise HTTPException(status_code=403, detail="Administrator access is required.")

    rows = db.execute(
        text("""
            SELECT da.id::text AS asset_id, da.original_filename,
                   da.ocr_status, dr.diary_number,
                   dr.category_id::text AS dak_category_id,
                   dr.subcategory_id::text AS dak_subcategory_id
            FROM public.document_assets da
            LEFT JOIN public.central_documents cd
              ON cd.id::text = da.id::text
            LEFT JOIN LATERAL (
                SELECT ra.receipt_id
                FROM public.receipt_attachments ra
                WHERE ra.storage_key = da.storage_key
                   OR (da.sha256_hash IS NOT NULL
                       AND ra.sha256_hash = da.sha256_hash)
                ORDER BY (ra.storage_key = da.storage_key) DESC,
                         ra.uploaded_at DESC
                LIMIT 1
            ) ra ON TRUE
            LEFT JOIN public.task_attachments ta
              ON ta.document_asset_id::text = da.id::text
            LEFT JOIN public.work_task_notes tn
              ON upper(COALESCE(cd.context_type, da.source_type)) = 'TASK_NOTE'
             AND tn.id::text = COALESCE(cd.context_id::text, ta.note_id::text)
            LEFT JOIN public.work_tasks wt
              ON (
                   upper(COALESCE(cd.context_type, da.source_type)) = 'TASK'
                   AND wt.id::text = COALESCE(cd.context_id::text, ta.task_id::text)
                 )
                 OR (
                   upper(COALESCE(cd.context_type, da.source_type)) = 'TASK_NOTE'
                   AND wt.id = COALESCE(tn.task_id, ta.task_id)
                 )
            JOIN public.document_receipts dr
              ON dr.id::text = COALESCE(
                   CASE
                       WHEN upper(COALESCE(cd.context_type, da.source_type)) = 'DAK'
                         THEN cd.context_id::text
                       ELSE NULL
                   END,
                   wt.receipt_id::text,
                   ra.receipt_id::text
                 )
            WHERE upper(COALESCE(cd.context_type, da.source_type))
                  IN ('DAK', 'TASK', 'TASK_NOTE')
              AND dr.category_id IS NOT NULL
            ORDER BY da.created_at, da.id
            LIMIT :limit
        """),
        {"limit": limit},
    ).mappings().all()

    candidates = [dict(row) for row in rows]
    if apply:
        for row in candidates:
            background_tasks.add_task(process_asset, row["asset_id"])

    return {
        "mode": "queued" if apply else "dry_run",
        "candidate_count": len(candidates),
        "limit": limit,
        "files": candidates,
        "message": (
            "Existing assets queued for reindex. Original files and SQL attachment IDs were not replaced."
            if apply else
            "Preview only. Review these receipt-linked assets, then repeat with apply=true to reindex."
        ),
    }


def _require_dak_read_permission(db: Session, user) -> None:
    if _is_admin_user(db, user):
        return

    granted = set(
        db.execute(
            text("""
                SELECT DISTINCT p.permission_code
                FROM public.user_roles ur
                JOIN public.app_roles r
                  ON r.id=ur.role_id AND r.is_active=true
                JOIN public.role_permissions rp ON rp.role_id=r.id
                JOIN public.app_permissions p
                  ON p.id=rp.permission_id AND p.is_active=true
                WHERE ur.user_id=:uid
            """),
            {"uid": user.id},
        ).scalars().all()
    )

    if "dak.read" not in granted:
        raise HTTPException(
            status_code=403,
            detail="Missing permission: dak.read",
        )


@router.get("/files/{asset_id}")
def download_file(
    asset_id: str,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    row = db.execute(
        text("""
            SELECT file_path, original_filename, mime_type,
                   context_type, context_id, retention_type, uploaded_by_user_id
            FROM public.central_documents
            WHERE id::text = :asset_id
        """),
        {"asset_id": asset_id},
    ).mappings().first()

    if not row:
        raise HTTPException(status_code=404, detail="Document not found.")

    context_type = str(row["context_type"] or "").upper()
    if _is_admin_user(db, user):
        pass
    elif context_type == "DIRECT_UPLOAD":
        if str(row["uploaded_by_user_id"] or "") != str(user.id):
            raise HTTPException(status_code=403, detail="You cannot access another user's direct upload.")
    elif context_type == "DAK" and row["context_id"]:
        _require_dak_read_permission(db, user)
        receipt_access = db.execute(
            text("""
                SELECT 1
                FROM public.document_receipts r
                WHERE r.id::text = :receipt_id
                  AND (
                    r.created_for_user_id::text = :user_id
                    OR EXISTS (
                        SELECT 1 FROM public.work_tasks wt
                        WHERE wt.receipt_id::text = r.id::text
                          AND wt.assigned_to_user_id::text = :user_id
                    )
                    OR EXISTS (
                        SELECT 1 FROM public.user_post_assignments upa
                        WHERE upa.user_id::text = :user_id
                          AND upa.post_id::text = r.assigned_post_id::text
                          AND upa.valid_to IS NULL
                    )
                  )
                LIMIT 1
            """),
            {"receipt_id": str(row["context_id"]), "user_id": str(user.id)},
        ).first()
        if not receipt_access:
            raise HTTPException(status_code=403, detail="This DAK is not assigned to your account.")
    elif context_type == "DRAFT_VERSION" and row["context_id"]:
        can_read_drafts = db.execute(text("""
            SELECT 1
            FROM public.user_roles ur
            JOIN public.app_roles r ON r.id=ur.role_id AND r.is_active=true
            JOIN public.role_permissions rp ON rp.role_id=r.id
            JOIN public.app_permissions p ON p.id=rp.permission_id AND p.is_active=true
            WHERE ur.user_id::text=:uid AND p.permission_code='drafts.read'
            LIMIT 1
        """), {"uid": str(user.id)}).scalar()
        if not can_read_drafts:
            raise HTTPException(status_code=403, detail="Missing permission: drafts.read.")
        version_exists = db.execute(text("""
            SELECT 1 FROM public.draft_versions WHERE id::text=:vid
        """), {"vid": str(row["context_id"])}).scalar()
        if not version_exists:
            raise HTTPException(status_code=404, detail="Draft version not found.")
    elif context_type == "OFFICE_NOTE" and row["context_id"]:
        can_read_notes = db.execute(text("""
            SELECT 1
            FROM public.user_roles ur
            JOIN public.app_roles r ON r.id=ur.role_id AND r.is_active=true
            JOIN public.role_permissions rp ON rp.role_id=r.id
            JOIN public.app_permissions p ON p.id=rp.permission_id AND p.is_active=true
            WHERE ur.user_id::text=:uid AND p.permission_code='notes.read'
            LIMIT 1
        """), {"uid": str(user.id)}).scalar()
        if not can_read_notes:
            raise HTTPException(status_code=403, detail="Missing permission: notes.read.")
        note_exists = db.execute(text("""
            SELECT 1 FROM public.office_notes WHERE id::text=:nid
        """), {"nid": str(row["context_id"])}).scalar()
        if not note_exists:
            raise HTTPException(status_code=404, detail="Office Note not found.")
    elif context_type == "TASK" and row["context_id"]:
        _task_context(db, str(row["context_id"]), user)
    elif context_type == "TASK_NOTE" and row["context_id"]:
        note = db.execute(
            text("SELECT task_id FROM public.work_task_notes WHERE id = CAST(:note_id AS uuid)"),
            {"note_id": str(row["context_id"])},
        ).first()
        if not note:
            raise HTTPException(status_code=404, detail="Task note not found.")
        _task_context(db, str(note[0]), user)
    else:
        raise HTTPException(status_code=403, detail="File context is missing or unsupported.")

    file_path = Path(row["file_path"])
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="File missing from vault.")

    return FileResponse(
        path=file_path,
        media_type=row["mime_type"] or "application/octet-stream",
        filename=row["original_filename"] or file_path.name,
    )

"""Office Notes API for the existing SmartDMS schema.

Notes are numbered per Office File. Yellow notes remain editable while working;
confirmation finalizes the current version and turns the note Green/read-only.
Database access is restricted to the explicitly configured, unprotected database.
"""

import hashlib
import json
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import get_db
from app.current_user import get_current_user
from app.database_safety import require_configured_database

router = APIRouter(prefix="/api/office-notes", tags=["Office Notes"])


NOTE_MASTER_TABLES = {
    "note-types": ("note_types", "type_name"),
}


class NoteCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    office_file_id: str
    note_type: str = Field(min_length=1, max_length=100)
    note_title: str | None = Field(default=None, max_length=500)
    content: str = Field(min_length=1)
    change_summary: str | None = None


class NoteVersionCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    content: str = Field(min_length=1)
    change_summary: str | None = None


def _guard_database(db: Session) -> None:
    require_configured_database(db, "office-note operation")


def _require_permission(db: Session, user: Any, permission: str) -> None:
    is_admin = db.execute(text("""
        SELECT EXISTS (
            SELECT 1 FROM public.users
            WHERE id::text=:uid AND lower(role) IN ('admin', 'system_admin', 'super_admin')
        ) OR EXISTS (
            SELECT 1 FROM public.user_roles ur
            JOIN public.app_roles r ON r.id=ur.role_id AND r.is_active=true
            WHERE ur.user_id::text=:uid
              AND upper(r.role_code) IN ('ADMIN', 'SYSTEM_ADMIN', 'SUPER_ADMIN')
        )
    """), {"uid": str(user.id)}).scalar()
    if is_admin:
        return
    granted = set(
        db.execute(
            text("""
        SELECT DISTINCT p.permission_code
        FROM public.user_roles ur
        JOIN public.app_roles r ON r.id=ur.role_id AND r.is_active=true
        JOIN public.role_permissions rp ON rp.role_id=r.id
        JOIN public.app_permissions p ON p.id=rp.permission_id AND p.is_active=true
        WHERE ur.user_id=:uid
    """),
            {"uid": user.id},
        )
        .scalars()
        .all()
    )
    if permission not in granted:
        raise HTTPException(status_code=403, detail=f"Missing permission: {permission}")


def _sha256(value: str | None) -> str | None:
    if value is None:
        return None
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _audit(
    db: Session, note_id: str, event_type: str, user_id: str, after: dict
) -> None:
    # workflow_events.actor_user_id has an FK to user_accounts, so keep it NULL
    # and preserve the actor inside after_data (safe + auditable).
    payload = dict(after)
    payload["_actor_user_id"] = user_id
    db.execute(
        text("""
        INSERT INTO public.workflow_events
        (target_type, target_id, event_type, event_at, after_data)
        VALUES ('office_note', :tid, :event, :at, CAST(:after AS jsonb))
    """),
        {
            "tid": note_id,
            "event": event_type,
            "at": datetime.now(UTC),
            "after": json.dumps(payload, default=str),
        },
    )


def _note_or_404(db: Session, note_id: str):
    row = (
        db.execute(
            text("SELECT * FROM public.office_notes WHERE id=:id"), {"id": note_id}
        )
        .mappings()
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Note not found")
    return row


@router.get("/masters/{master_name}")
def note_masters(
    master_name: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    limit: int = Query(200, ge=1, le=500),
):
    _guard_database(db)
    _require_permission(db, user, "notes.read")
    spec = NOTE_MASTER_TABLES.get(master_name)
    if not spec:
        raise HTTPException(status_code=404, detail="Unknown note master")
    table, label = spec
    rows = (
        db.execute(
            text(
                f'SELECT id::text AS id, "{label}" AS name FROM public."{table}" '
                f'WHERE is_active=true ORDER BY "{label}" LIMIT :limit'
            ),
            {"limit": limit},
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.get("/references/sections")
def list_note_sections(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    limit: int = Query(300, ge=1, le=500),
):
    _guard_database(db)
    _require_permission(db, user, "notes.read")
    rows = db.execute(text("""
        SELECT id::text AS id, unit_name AS name
        FROM public.organization_units
        WHERE unit_type='SECTION' AND is_active=true
        ORDER BY unit_name LIMIT :limit
    """), {"limit": limit}).mappings().all()
    return {"items": [dict(row) for row in rows], "count": len(rows)}


@router.get("/references/office-files")
def list_note_office_files(
    section_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    q: str = "",
    limit: int = Query(100, ge=1, le=300),
):
    _guard_database(db)
    _require_permission(db, user, "notes.read")
    pattern = f"%{q.strip()}%"
    rows = db.execute(text("""
        SELECT f.id::text AS id, f.file_number, f.file_title, f.file_status,
               ou.unit_name AS section_name
        FROM public.office_files f
        LEFT JOIN public.organization_units ou ON ou.id::text=f.section_id::text
        WHERE f.section_id::text=:sid
          AND (:q='' OR f.file_number ILIKE :pattern OR f.file_title ILIKE :pattern)
        ORDER BY f.opened_on DESC NULLS LAST, f.file_number
        LIMIT :limit
    """), {"sid": section_id, "q": q.strip(), "pattern": pattern, "limit": limit}).mappings().all()
    return {"items": [dict(row) for row in rows], "count": len(rows)}


@router.get("/file/{file_id}")
def list_notes_for_file(
    file_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "notes.read")
    exists = db.execute(
        text("SELECT 1 FROM public.office_files WHERE id=:id"), {"id": file_id}
    ).scalar()
    if not exists:
        raise HTTPException(status_code=404, detail="Office file not found")
    rows = (
        db.execute(
            text("""
        SELECT n.id, n.note_number, n.note_type, n.note_title, n.note_status,
               n.created_at, n.sent_at, n.confirmed_at, n.current_version_id,
               creator.display_name AS created_by_name,
               nv.content_plain_text, nv.content_html, nv.version_number, nv.is_finalized,
               nv.change_summary,
               COALESCE((
                   SELECT json_agg(json_build_object(
                       'id', na.id::text,
                       'document_asset_id', da.id::text,
                       'original_filename', da.original_filename,
                       'mime_type', da.mime_type,
                       'size_bytes', da.size_bytes,
                       'description', na.description,
                       'attachment_role', na.attachment_role,
                       'version_number', av.version_number
                   ) ORDER BY na.display_order, na.uploaded_at)
                   FROM public.note_attachments na
                   JOIN public.document_assets da ON da.id::text=na.document_asset_id::text
                   LEFT JOIN public.note_versions av ON av.id::text=na.note_version_id::text
                   WHERE na.note_id::text=n.id::text
               ), '[]'::json) AS attachments
        FROM public.office_notes n
        LEFT JOIN public.users creator ON creator.id::text=n.created_by_user_id::text
        LEFT JOIN public.note_versions nv ON nv.id = n.current_version_id
        WHERE n.office_file_id = :fid
        ORDER BY n.note_number ASC
    """),
            {"fid": file_id},
        )
        .mappings()
        .all()
    )
    return {"items": [dict(r) for r in rows], "count": len(rows)}


@router.post("", status_code=201)
def create_note(
    payload: NoteCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "notes.create")
    file_row = (
        db.execute(
            text("SELECT id FROM public.office_files WHERE id=:id"),
            {"id": payload.office_file_id},
        )
        .mappings()
        .first()
    )
    if not file_row:
        raise HTTPException(status_code=404, detail="Office file not found")
    if payload.note_type.strip().upper() != "YELLOW":
        raise HTTPException(status_code=422, detail="New notes must start as Yellow Notes. Green Notes are created only by confirmation.")
    try:
        # Auto-number per file, serialized by an advisory lock on the file.
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:k))"),
            {"k": f"smartdms-note:{payload.office_file_id}"},
        )
        last = db.execute(
            text(
                "SELECT COALESCE(MAX(note_number),0) FROM public.office_notes WHERE office_file_id=:fid"
            ),
            {"fid": payload.office_file_id},
        ).scalar()
        note_number = int(last) + 1

        now = datetime.now(UTC)
        note_row = (
            db.execute(
                text("""
            INSERT INTO public.office_notes
            (office_file_id, note_number, note_type, note_title, note_status,
             created_by_user_id, created_at, record_version)
            VALUES (:fid, :num, :type, :title, 'WORKING', :uid, :at, 1)
            RETURNING *
        """),
                {
                    "fid": payload.office_file_id,
                    "num": note_number,
                    "type": payload.note_type,
                    "title": payload.note_title,
                    "uid": str(user.id),
                    "at": now,
                },
            )
            .mappings()
            .one()
        )
        note_id = str(note_row["id"])

        version_row = (
            db.execute(
                text("""
            INSERT INTO public.note_versions
            (note_id, version_number, content_plain_text, content_hash_sha256,
             version_kind, created_by_user_id, created_at, change_summary, is_finalized)
            VALUES (:nid, 1, :content, :hash, 'NOTE', :uid, :at, :summary, false)
            RETURNING *
        """),
                {
                    "nid": note_id,
                    "content": payload.content,
                    "hash": _sha256(payload.content),
                    "uid": str(user.id),
                    "at": now,
                    "summary": payload.change_summary or "Initial note",
                },
            )
            .mappings()
            .one()
        )

        db.execute(
            text(
                "UPDATE public.office_notes SET current_version_id=:vid WHERE id=:nid"
            ),
            {"vid": str(version_row["id"]), "nid": note_id},
        )

        _audit(db, note_id, "NOTE_CREATED", str(user.id), dict(note_row))
        db.commit()
        return dict(note_row)
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=422,
            detail="Note could not be saved. Check the file and note type; no partial note was committed.",
        )


@router.get("/{note_id}/versions")
def list_note_versions(
    note_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "notes.read")
    _note_or_404(db, note_id)
    rows = db.execute(text("""
        SELECT nv.id::text AS id, nv.version_number, nv.content_plain_text, nv.content_html,
               nv.content_hash_sha256, nv.version_kind, nv.created_by_user_id, nv.created_at,
               nv.change_summary, nv.is_finalized, nv.finalized_at, nv.finalized_by_user_id,
               creator.display_name AS created_by_name, finalizer.display_name AS finalized_by_name
        FROM public.note_versions nv
        LEFT JOIN public.users creator ON creator.id::text=nv.created_by_user_id::text
        LEFT JOIN public.users finalizer ON finalizer.id::text=nv.finalized_by_user_id::text
        WHERE nv.note_id::text=:nid
        ORDER BY nv.version_number DESC
    """), {"nid": note_id}).mappings().all()
    return {"items": [dict(row) for row in rows], "count": len(rows)}


@router.post("/{note_id}/versions", status_code=201)
def add_note_version(
    note_id: str,
    payload: NoteVersionCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "notes.create")
    note = _note_or_404(db, note_id)
    if note["note_status"] != "WORKING":
        raise HTTPException(
            status_code=409, detail="Only working (yellow) notes can be edited."
        )

    now = datetime.now(UTC)
    try:
        last_version = db.execute(
            text(
                "SELECT COALESCE(MAX(version_number),0) FROM public.note_versions WHERE note_id=:nid"
            ),
            {"nid": note_id},
        ).scalar()
        next_version = int(last_version) + 1
        version_row = (
            db.execute(
                text("""
            INSERT INTO public.note_versions
            (note_id, version_number, content_plain_text, content_hash_sha256,
             version_kind, created_by_user_id, created_at, change_summary, is_finalized)
            VALUES (:nid, :vnum, :content, :hash, 'NOTE', :uid, :at, :summary, false)
            RETURNING *
        """),
                {
                    "nid": note_id,
                    "vnum": next_version,
                    "content": payload.content,
                    "hash": _sha256(payload.content),
                    "uid": str(user.id),
                    "at": now,
                    "summary": payload.change_summary or "Edited note",
                },
            )
            .mappings()
            .one()
        )
        db.execute(
            text(
                "UPDATE public.office_notes SET current_version_id=:vid, record_version=record_version+1 WHERE id=:nid"
            ),
            {"vid": str(version_row["id"]), "nid": note_id},
        )
        _audit(db, note_id, "NOTE_VERSION_ADDED", str(user.id), dict(version_row))
        db.commit()
        return dict(version_row)
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=422,
            detail="Note version could not be saved; no partial change was committed.",
        )


@router.post("/{note_id}/send")
def send_note(
    note_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "notes.create")
    note = _note_or_404(db, note_id)
    if note["note_status"] != "WORKING":
        raise HTTPException(
            status_code=409,
            detail="Only working (yellow) notes can be sent for approval.",
        )

    now = datetime.now(UTC)
    try:
        db.execute(
            text("""
            UPDATE public.office_notes
            SET note_status='SENT', sent_at=:at, sent_by_user_id=:uid, record_version=record_version+1
            WHERE id=:nid
        """),
            {"at": now, "uid": str(user.id), "nid": note_id},
        )
        _audit(db, note_id, "NOTE_SENT", str(user.id), {"note_status": "SENT"})
        db.commit()
        return dict(_note_or_404(db, note_id))
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(status_code=422, detail="Note could not be sent.")


@router.post("/{note_id}/confirm")
def confirm_note(
    note_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    _guard_database(db)
    _require_permission(db, user, "notes.approve")
    note = _note_or_404(db, note_id)
    if note["note_status"] != "SENT":
        raise HTTPException(
            status_code=409,
            detail="Only sent notes can be confirmed (approved) to green.",
        )
    if not note["current_version_id"]:
        raise HTTPException(
            status_code=409, detail="Note has no content version to finalize."
        )

    now = datetime.now(UTC)
    try:
        # Finalize the current version (green = immutable), then confirm the note.
        db.execute(
            text("""
            UPDATE public.note_versions
            SET is_finalized=true, finalized_at=:at, finalized_by_user_id=:uid
            WHERE id=:vid
        """),
            {"at": now, "uid": str(user.id), "vid": note["current_version_id"]},
        )
        db.execute(
            text("""
            UPDATE public.office_notes
            SET note_type='GREEN', note_status='CONFIRMED', confirmed_at=:at, confirmed_by_user_id=:uid,
                record_version=record_version+1
            WHERE id=:nid
        """),
            {"at": now, "uid": str(user.id), "nid": note_id},
        )
        _audit(
            db, note_id, "NOTE_CONFIRMED", str(user.id), {"note_status": "CONFIRMED"}
        )
        db.commit()
        return dict(_note_or_404(db, note_id))
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(status_code=422, detail="Note could not be confirmed.")

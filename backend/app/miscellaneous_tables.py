import csv
import io
import mimetypes
import uuid
from pathlib import Path
from datetime import date
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.config import settings
from app.current_user import get_current_user, get_db

router = APIRouter(prefix="/api/miscellaneous", tags=["Miscellaneous Tables"])
ADMIN_ROLES = {"admin", "system_admin", "super_admin"}


def _is_admin(db, user):
    role = db.execute(text("SELECT role FROM public.users WHERE id=:uid"), {"uid": user.id}).scalar()
    return str(role or "").lower() in ADMIN_ROLES


def _admin(db, user):
    if not _is_admin(db, user):
        raise HTTPException(status_code=403, detail="Only administrators can manage categories and subcategories.")


def _id(value):
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError, AttributeError) as exc:
        raise HTTPException(status_code=422, detail="Invalid identifier.") from exc


def _table(db, table_id):
    row = db.execute(text("""
        SELECT t.id::text, t.name, t.description, t.category_id::text, t.subcategory_id::text,
               c.name AS category_name, s.name AS subcategory_name, t.created_at, t.updated_at
        FROM public.misc_tables t JOIN public.misc_categories c ON c.id=t.category_id
        LEFT JOIN public.misc_subcategories s ON s.id=t.subcategory_id
        WHERE t.id=CAST(:id AS uuid) AND t.deleted_at IS NULL
    """), {"id": _id(table_id)}).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Table not found.")
    return row


class NamePayload(BaseModel):
    name: str = Field(min_length=1, max_length=160)


class SubcategoryPayload(NamePayload):
    category_id: str


class TablePayload(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = None
    category_id: str
    subcategory_id: str | None = None


class ColumnPayload(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    data_type: str = "text"
    options: list[str] = Field(default_factory=list)


class RowPayload(BaseModel):
    values: dict[str, str | int | float | None] = Field(default_factory=dict)


@router.get("/categories")
def categories(db: Session = Depends(get_db), user=Depends(get_current_user)):
    rows = db.execute(text("""
        SELECT c.id::text, c.name,
          COALESCE(json_agg(json_build_object('id',s.id::text,'name',s.name) ORDER BY s.name)
          FILTER (WHERE s.id IS NOT NULL),'[]'::json) AS subcategories
        FROM public.misc_categories c
        LEFT JOIN public.misc_subcategories s ON s.category_id=c.id AND s.deleted_at IS NULL
        WHERE c.deleted_at IS NULL GROUP BY c.id ORDER BY c.name
    """)).mappings().all()
    return {"items": [dict(r) for r in rows], "can_manage_categories": _is_admin(db, user)}


@router.post("/categories", status_code=201)
def create_category(payload: NamePayload, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _admin(db, user)
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Category name is required.")
    try:
        row = db.execute(text("INSERT INTO public.misc_categories(name,created_by) VALUES(:name,:uid) RETURNING id::text,name"),
                         {"name": name, "uid": user.id}).mappings().one()
        db.commit()
        return dict(row)
    except Exception:
        db.rollback()
        raise HTTPException(status_code=409, detail="Category name already exists or is invalid.")


@router.patch("/categories/{category_id}")
def rename_category(category_id: str, payload: NamePayload, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _admin(db, user)
    row = db.execute(text("UPDATE public.misc_categories SET name=:name,updated_at=now() WHERE id=CAST(:id AS uuid) AND deleted_at IS NULL RETURNING id::text,name"),
                     {"id": _id(category_id), "name": payload.name.strip()}).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Category not found.")
    db.commit()
    return dict(row)


@router.delete("/categories/{category_id}")
def delete_category(category_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _admin(db, user)
    cid = _id(category_id)
    count = db.execute(text("SELECT count(*) FROM public.misc_tables WHERE category_id=CAST(:id AS uuid) AND deleted_at IS NULL"), {"id": cid}).scalar_one()
    if count:
        raise HTTPException(status_code=409, detail="Move or delete tables in this category before deleting it.")
    db.execute(text("UPDATE public.misc_categories SET deleted_at=now() WHERE id=CAST(:id AS uuid)"), {"id": cid})
    db.execute(text("UPDATE public.misc_subcategories SET deleted_at=now() WHERE category_id=CAST(:id AS uuid)"), {"id": cid})
    db.commit()
    return {"status": "deleted"}


@router.post("/subcategories", status_code=201)
def create_subcategory(payload: SubcategoryPayload, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _admin(db, user)
    cid = _id(payload.category_id)
    if not db.execute(text("SELECT 1 FROM public.misc_categories WHERE id=CAST(:id AS uuid) AND deleted_at IS NULL"), {"id": cid}).first():
        raise HTTPException(status_code=404, detail="Category not found.")
    row = db.execute(text("INSERT INTO public.misc_subcategories(category_id,name,created_by) VALUES(CAST(:cid AS uuid),:name,:uid) RETURNING id::text,category_id::text,name"),
                     {"cid": cid, "name": payload.name.strip(), "uid": user.id}).mappings().one()
    db.commit()
    return dict(row)


@router.patch("/subcategories/{subcategory_id}")
def rename_subcategory(subcategory_id: str, payload: NamePayload, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _admin(db, user)
    row = db.execute(text("UPDATE public.misc_subcategories SET name=:name,updated_at=now() WHERE id=CAST(:id AS uuid) AND deleted_at IS NULL RETURNING id::text,category_id::text,name"),
                     {"id": _id(subcategory_id), "name": payload.name.strip()}).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Subcategory not found.")
    db.commit()
    return dict(row)


@router.delete("/subcategories/{subcategory_id}")
def delete_subcategory(subcategory_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _admin(db, user)
    sid = _id(subcategory_id)
    count = db.execute(text("SELECT count(*) FROM public.misc_tables WHERE subcategory_id=CAST(:id AS uuid) AND deleted_at IS NULL"), {"id": sid}).scalar_one()
    if count:
        raise HTTPException(status_code=409, detail="Move or delete tables in this subcategory before deleting it.")
    db.execute(text("UPDATE public.misc_subcategories SET deleted_at=now() WHERE id=CAST(:id AS uuid)"), {"id": sid})
    db.commit()
    return {"status": "deleted"}


@router.get("/tables")
def list_tables(category_id: str | None = None, subcategory_id: str | None = None,
                date_from: date | None = None, date_to: date | None = None,
                db: Session = Depends(get_db), user=Depends(get_current_user)):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=422, detail="Start date must be before end date.")
    clauses = ["t.deleted_at IS NULL"]
    params = {}
    for key, value in (("category_id", category_id), ("subcategory_id", subcategory_id)):
        if value:
            params[key] = _id(value)
            clauses.append("t." + key + "=CAST(:" + key + " AS uuid)")
    for key, value, op in (("date_from", date_from, ">="), ("date_to", date_to, "<=")):
        if value:
            params[key] = value
            clauses.append("t.created_at::date " + op + " :" + key)
    rows = db.execute(text("""
        SELECT t.id::text,t.name,t.description,t.category_id::text,t.subcategory_id::text,
               c.name AS category_name,s.name AS subcategory_name,t.created_at,t.updated_at,
               (SELECT count(*) FROM public.misc_table_rows r WHERE r.table_id=t.id AND r.deleted_at IS NULL) AS row_count
        FROM public.misc_tables t JOIN public.misc_categories c ON c.id=t.category_id
        LEFT JOIN public.misc_subcategories s ON s.id=t.subcategory_id
        WHERE """ + " AND ".join(clauses) + " ORDER BY t.updated_at DESC,t.name"), params).mappings().all()
    return {"items": [dict(r) for r in rows]}


@router.post("/tables", status_code=201)
def create_table(payload: TablePayload, db: Session = Depends(get_db), user=Depends(get_current_user)):
    cid = _id(payload.category_id)
    sid = _id(payload.subcategory_id) if payload.subcategory_id else None
    valid = db.execute(text("""
        SELECT 1 FROM public.misc_categories c WHERE c.id=CAST(:cid AS uuid) AND c.deleted_at IS NULL
        AND (CAST(:sid AS uuid) IS NULL OR EXISTS(SELECT 1 FROM public.misc_subcategories s WHERE s.id=CAST(:sid AS uuid) AND s.category_id=c.id AND s.deleted_at IS NULL))
    """), {"cid": cid, "sid": sid}).first()
    if not valid:
        raise HTTPException(status_code=422, detail="Choose a valid category and matching subcategory.")
    row = db.execute(text("""
        INSERT INTO public.misc_tables(name,description,category_id,subcategory_id,created_by)
        VALUES(:name,:description,CAST(:cid AS uuid),CAST(:sid AS uuid),:uid)
        RETURNING id::text,name,description,category_id::text,subcategory_id::text,created_at,updated_at
    """), {"name": payload.name.strip(), "description": payload.description, "cid": cid, "sid": sid, "uid": user.id}).mappings().one()
    db.commit()
    return dict(row)


@router.get("/tables/{table_id}")
def get_table(table_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    table = _table(db, table_id)
    columns = db.execute(text("SELECT id::text,name,data_type,options,position FROM public.misc_table_columns WHERE table_id=CAST(:id AS uuid) AND deleted_at IS NULL ORDER BY position,id"), {"id": table_id}).mappings().all()
    rows = db.execute(text("SELECT id::text,serial_no,created_at,updated_at FROM public.misc_table_rows WHERE table_id=CAST(:id AS uuid) AND deleted_at IS NULL ORDER BY serial_no"), {"id": table_id}).mappings().all()
    ids = [r["id"] for r in rows]
    cells = db.execute(text("SELECT row_id::text,column_id::text,value FROM public.misc_table_cells WHERE row_id=ANY(CAST(:ids AS uuid[]))"), {"ids": ids}).mappings().all() if ids else []
    files = db.execute(text("SELECT id::text,row_id::text,original_filename,mime_type,size_bytes,created_at FROM public.misc_table_attachments WHERE row_id=ANY(CAST(:ids AS uuid[])) AND deleted_at IS NULL ORDER BY created_at"), {"ids": ids}).mappings().all() if ids else []
    values = {}
    for cell in cells:
        values.setdefault(cell["row_id"], {})[cell["column_id"]] = cell["value"]
    attachments = {}
    for f in files:
        attachments.setdefault(f["row_id"], []).append(dict(f))
    return {"table": dict(table), "columns": [dict(c) for c in columns],
            "rows": [{**dict(r), "values": values.get(r["id"], {}), "attachments": attachments.get(r["id"], [])} for r in rows]}


@router.patch("/tables/{table_id}")
def update_table(table_id: str, payload: TablePayload, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _table(db, table_id)
    cid = _id(payload.category_id)
    sid = _id(payload.subcategory_id) if payload.subcategory_id else None
    valid = db.execute(text("""
        SELECT 1 FROM public.misc_categories c WHERE c.id=CAST(:cid AS uuid) AND c.deleted_at IS NULL
        AND (CAST(:sid AS uuid) IS NULL OR EXISTS(SELECT 1 FROM public.misc_subcategories s WHERE s.id=CAST(:sid AS uuid) AND s.category_id=c.id AND s.deleted_at IS NULL))
    """), {"cid": cid, "sid": sid}).first()
    if not valid:
        raise HTTPException(status_code=422, detail="Invalid category or subcategory.")
    db.execute(text("UPDATE public.misc_tables SET name=:name,description=:description,category_id=CAST(:cid AS uuid),subcategory_id=CAST(:sid AS uuid),updated_at=now() WHERE id=CAST(:id AS uuid)"),
               {"id": table_id, "name": payload.name.strip(), "description": payload.description, "cid": cid, "sid": sid})
    db.commit()
    return {"status": "updated"}


@router.delete("/tables/{table_id}")
def delete_table(table_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _table(db, table_id)
    db.execute(text("UPDATE public.misc_tables SET deleted_at=now(),updated_at=now() WHERE id=CAST(:id AS uuid)"), {"id": table_id})
    db.commit()
    return {"status": "deleted"}


@router.post("/tables/{table_id}/columns", status_code=201)
def add_column(table_id: str, payload: ColumnPayload, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _table(db, table_id)
    if payload.data_type not in {"text","number","date","datetime","dropdown"}:
        raise HTTPException(status_code=422, detail="Unsupported column type.")
    options = [str(v).strip() for v in payload.options if str(v).strip()]
    if payload.data_type == "dropdown" and not options:
        raise HTTPException(status_code=422, detail="Add at least one dropdown option.")
    pos = db.execute(text("SELECT COALESCE(max(position),0)+1 FROM public.misc_table_columns WHERE table_id=CAST(:id AS uuid) AND deleted_at IS NULL"), {"id": table_id}).scalar_one()
    import json
    row = db.execute(text("INSERT INTO public.misc_table_columns(table_id,name,data_type,options,position) VALUES(CAST(:tid AS uuid),:name,:type,CAST(:opts AS jsonb),:pos) RETURNING id::text,name,data_type,options,position"),
                     {"tid": table_id, "name": payload.name.strip(), "type": payload.data_type, "opts": json.dumps(options), "pos": pos}).mappings().one()
    db.commit()
    return dict(row)


@router.patch("/columns/{column_id}")
def update_column(column_id: str, payload: ColumnPayload, db: Session = Depends(get_db), user=Depends(get_current_user)):
    col = db.execute(text("SELECT table_id FROM public.misc_table_columns WHERE id=CAST(:id AS uuid) AND deleted_at IS NULL"), {"id": _id(column_id)}).first()
    if not col:
        raise HTTPException(status_code=404, detail="Column not found.")
    if payload.data_type not in {"text","number","date","datetime","dropdown"}:
        raise HTTPException(status_code=422, detail="Unsupported column type.")
    opts = [str(v).strip() for v in payload.options if str(v).strip()]
    if payload.data_type == "dropdown" and not opts:
        raise HTTPException(status_code=422, detail="Add at least one dropdown option.")
    import json
    db.execute(text("UPDATE public.misc_table_columns SET name=:name,data_type=:type,options=CAST(:opts AS jsonb),updated_at=now() WHERE id=CAST(:id AS uuid)"),
               {"id": column_id, "name": payload.name.strip(), "type": payload.data_type, "opts": json.dumps(opts)})
    db.execute(text("UPDATE public.misc_tables SET updated_at=now() WHERE id=:id"), {"id": col[0]})
    db.commit()
    return {"status": "updated"}


@router.delete("/columns/{column_id}")
def delete_column(column_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    col = db.execute(text("SELECT table_id FROM public.misc_table_columns WHERE id=CAST(:id AS uuid) AND deleted_at IS NULL"), {"id": _id(column_id)}).first()
    if not col:
        raise HTTPException(status_code=404, detail="Column not found.")
    db.execute(text("UPDATE public.misc_table_columns SET deleted_at=now() WHERE id=CAST(:id AS uuid)"), {"id": column_id})
    db.execute(text("DELETE FROM public.misc_table_cells WHERE column_id=CAST(:id AS uuid)"), {"id": column_id})
    db.execute(text("UPDATE public.misc_tables SET updated_at=now() WHERE id=:tid"), {"tid": col[0]})
    db.commit()
    return {"status": "deleted"}


def _validate_values(db, table_id, values):
    columns = db.execute(text("SELECT id::text,data_type,options FROM public.misc_table_columns WHERE table_id=CAST(:id AS uuid) AND deleted_at IS NULL"), {"id": table_id}).mappings().all()
    allowed = {c["id"]: c for c in columns}
    for key, value in values.items():
        if key not in allowed:
            raise HTTPException(status_code=422, detail="A submitted column does not belong to this table.")
        if value is not None and allowed[key]["data_type"] == "dropdown" and str(value) not in (allowed[key]["options"] or []):
            raise HTTPException(status_code=422, detail="A value is not in the dropdown options.")


@router.post("/tables/{table_id}/rows", status_code=201)
def create_row(table_id: str, payload: RowPayload, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _table(db, table_id)
    _validate_values(db, table_id, payload.values)
    row = db.execute(text("INSERT INTO public.misc_table_rows(table_id,created_by) VALUES(CAST(:id AS uuid),:uid) RETURNING id::text,serial_no,created_at,updated_at"),
                     {"id": table_id, "uid": user.id}).mappings().one()
    for cid, value in payload.values.items():
        if value is not None and str(value) != "":
            db.execute(text("INSERT INTO public.misc_table_cells(row_id,column_id,value) VALUES(CAST(:rid AS uuid),CAST(:cid AS uuid),:value)"),
                       {"rid": row["id"], "cid": cid, "value": str(value)})
    db.execute(text("UPDATE public.misc_tables SET updated_at=now() WHERE id=CAST(:id AS uuid)"), {"id": table_id})
    db.commit()
    return dict(row)


@router.patch("/rows/{row_id}")
def update_row(row_id: str, payload: RowPayload, db: Session = Depends(get_db), user=Depends(get_current_user)):
    row = db.execute(text("SELECT id::text,table_id::text FROM public.misc_table_rows WHERE id=CAST(:id AS uuid) AND deleted_at IS NULL"), {"id": _id(row_id)}).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Row not found.")
    _validate_values(db, row["table_id"], payload.values)
    for cid, value in payload.values.items():
        if value is None or str(value) == "":
            db.execute(text("DELETE FROM public.misc_table_cells WHERE row_id=CAST(:rid AS uuid) AND column_id=CAST(:cid AS uuid)"), {"rid": row_id, "cid": cid})
        else:
            db.execute(text("""
                INSERT INTO public.misc_table_cells(row_id,column_id,value) VALUES(CAST(:rid AS uuid),CAST(:cid AS uuid),:value)
                ON CONFLICT(row_id,column_id) DO UPDATE SET value=EXCLUDED.value,updated_at=now()
            """), {"rid": row_id, "cid": cid, "value": str(value)})
    db.execute(text("UPDATE public.misc_table_rows SET updated_at=now() WHERE id=CAST(:id AS uuid)"), {"id": row_id})
    db.execute(text("UPDATE public.misc_tables SET updated_at=now() WHERE id=CAST(:id AS uuid)"), {"id": row["table_id"]})
    db.commit()
    return {"status": "updated"}


@router.delete("/rows/{row_id}")
def delete_row(row_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    row = db.execute(text("SELECT id::text FROM public.misc_table_rows WHERE id=CAST(:id AS uuid) AND deleted_at IS NULL"), {"id": _id(row_id)}).first()
    if not row:
        raise HTTPException(status_code=404, detail="Row not found.")
    paths = db.execute(text("SELECT storage_path FROM public.misc_table_attachments WHERE row_id=CAST(:id AS uuid) AND deleted_at IS NULL"), {"id": row_id}).scalars().all()
    db.execute(text("UPDATE public.misc_table_attachments SET deleted_at=now() WHERE row_id=CAST(:id AS uuid)"), {"id": row_id})
    db.execute(text("UPDATE public.misc_table_rows SET deleted_at=now() WHERE id=CAST(:id AS uuid)"), {"id": row_id})
    db.commit()
    for p in paths:
        try: Path(p).unlink(missing_ok=True)
        except OSError: pass
    return {"status": "deleted"}


def _attachment_dir():
    root = Path(settings.vault_root).resolve() / "miscellaneous"
    root.mkdir(parents=True, exist_ok=True)
    return root


@router.post("/rows/{row_id}/attachments", status_code=201)
async def upload_attachment(row_id: str, file: UploadFile = File(...), db: Session = Depends(get_db), user=Depends(get_current_user)):
    if not db.execute(text("SELECT 1 FROM public.misc_table_rows WHERE id=CAST(:id AS uuid) AND deleted_at IS NULL"), {"id": _id(row_id)}).first():
        raise HTTPException(status_code=404, detail="Row not found.")
    filename = Path(file.filename or "attachment").name
    content = await file.read(settings.max_file_size + 1)
    if not content:
        raise HTTPException(status_code=422, detail="Empty files cannot be uploaded.")
    if len(content) > settings.max_file_size:
        raise HTTPException(status_code=413, detail="File exceeds the configured upload limit.")
    aid = str(uuid.uuid4())
    path = _attachment_dir() / aid
    try:
        path.write_bytes(content)
        rec = db.execute(text("""
            INSERT INTO public.misc_table_attachments(id,row_id,original_filename,storage_path,mime_type,size_bytes,uploaded_by)
            VALUES(CAST(:id AS uuid),CAST(:rid AS uuid),:name,:path,:mime,:size,:uid)
            RETURNING id::text,row_id::text,original_filename,mime_type,size_bytes,created_at
        """), {"id": aid, "rid": row_id, "name": filename, "path": str(path),
               "mime": file.content_type or mimetypes.guess_type(filename)[0] or "application/octet-stream",
               "size": len(content), "uid": user.id}).mappings().one()
        db.commit()
        return dict(rec)
    except Exception:
        db.rollback()
        path.unlink(missing_ok=True)
        raise


@router.get("/attachments/{attachment_id}")
def open_attachment(attachment_id: str, download: bool = False, db: Session = Depends(get_db), user=Depends(get_current_user)):
    rec = db.execute(text("""
        SELECT a.storage_path,a.original_filename,a.mime_type
        FROM public.misc_table_attachments a
        JOIN public.misc_table_rows r ON r.id=a.row_id
        JOIN public.misc_tables t ON t.id=r.table_id
        WHERE a.id=CAST(:id AS uuid) AND a.deleted_at IS NULL AND r.deleted_at IS NULL AND t.deleted_at IS NULL
    """), {"id": _id(attachment_id)}).mappings().first()
    if not rec:
        raise HTTPException(status_code=404, detail="Attachment not found.")
    path = Path(rec["storage_path"]).resolve()
    if _attachment_dir() not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail="Attachment file is missing.")
    return FileResponse(str(path), media_type=rec["mime_type"], filename=rec["original_filename"],
                        content_disposition_type="attachment" if download else "inline")


@router.delete("/attachments/{attachment_id}")
def delete_attachment(attachment_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    rec = db.execute(text("SELECT storage_path FROM public.misc_table_attachments WHERE id=CAST(:id AS uuid) AND deleted_at IS NULL"), {"id": _id(attachment_id)}).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Attachment not found.")
    db.execute(text("UPDATE public.misc_table_attachments SET deleted_at=now() WHERE id=CAST(:id AS uuid)"), {"id": attachment_id})
    db.commit()
    try: Path(rec[0]).unlink(missing_ok=True)
    except OSError: pass
    return {"status": "deleted"}


@router.get("/tables/{table_id}/export.csv")
def export_csv(table_id: str, date_from: date | None = None, date_to: date | None = None,
               db: Session = Depends(get_db), user=Depends(get_current_user)):
    table = _table(db, table_id)
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=422, detail="Start date must be before end date.")
    cols = db.execute(text("SELECT id::text,name FROM public.misc_table_columns WHERE table_id=CAST(:id AS uuid) AND deleted_at IS NULL ORDER BY position"), {"id": table_id}).mappings().all()
    clauses = ["table_id=CAST(:id AS uuid)", "deleted_at IS NULL"]
    params = {"id": table_id}
    if date_from:
        clauses.append("created_at::date>=:date_from")
        params["date_from"] = date_from
    if date_to:
        clauses.append("created_at::date<=:date_to")
        params["date_to"] = date_to
    rows = db.execute(text("SELECT id::text,serial_no,created_at,updated_at FROM public.misc_table_rows WHERE " + " AND ".join(clauses) + " ORDER BY serial_no"), params).mappings().all()
    cells = db.execute(text("SELECT c.row_id::text,c.column_id::text,c.value FROM public.misc_table_cells c JOIN public.misc_table_rows r ON r.id=c.row_id WHERE r.table_id=CAST(:id AS uuid) AND r.deleted_at IS NULL"), {"id": table_id}).mappings().all()
    values = {}
    for c in cells: values.setdefault(c["row_id"], {})[c["column_id"]] = c["value"]
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(["S.No.", *[c["name"] for c in cols], "Created at", "Last updated"])
    for r in rows:
        writer.writerow([r["serial_no"], *[values.get(r["id"], {}).get(c["id"], "") for c in cols], r["created_at"].isoformat(), r["updated_at"].isoformat()])
    filename = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in table["name"]) or "miscellaneous_table"
    return Response(content="\ufeff" + stream.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="' + filename + '.csv"'})

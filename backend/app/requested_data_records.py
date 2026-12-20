from datetime import date, datetime
from io import StringIO
from uuid import UUID
import csv

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.current_user import get_current_user, get_db

router = APIRouter(prefix="/api/reports/requested-data", tags=["Requested Data Records"])
DATA_TYPES = ["CAF", "IPDR", "SDR", "CDR", "Tower Dump"]
OPTION_CATEGORIES = {"data_type", "device_name"}
IDENTIFIER_TYPES = {"Number", "IP", "MAC", "Cell ID"}
IDENTIFIER_DETAILS = {
    "Number": {"Landline Number", "Mobile Number"},
    "IP": {"Source IP", "Destination IP", "Public IP", "Other"},
    "MAC": {"MAC Address"},
    "Cell ID": {"Cell ID", "LAC", "TAC", "CGI", "ECGI", "Tower ID", "Other"},
}
TSP_OPTIONS = {"Airtel", "Jio", "VI", "BSNL"}



def require_admin(db: Session, user) -> None:
    role = db.execute(
        text("SELECT role FROM public.users WHERE id=:uid"), {"uid": user.id}
    ).scalar()
    if str(role or "").strip().lower() not in {"admin", "system_admin", "super_admin"}:
        raise HTTPException(403, "Admin access required for Requested Data Records.")


def require_admin_user(
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    require_admin(db, user)
    return user

class RecordPayload(BaseModel):
    requested_at: datetime
    identifier_type: str
    identifier_detail: str
    identifier_value: str = Field(min_length=1, max_length=1000)
    device_name: str | None = None
    data_type: str = Field(min_length=1, max_length=100)
    tsp: str
    date_from: date
    date_to: date
    received_date: date | None = None
    request_id: str | None = Field(default=None, max_length=150)
    originator: str | None = Field(default=None, max_length=250)
    person_name: str | None = Field(default=None, max_length=250)
    remarks: str | None = None
    action_status: str = "Pending"


class OptionPayload(BaseModel):
    value: str = Field(min_length=1, max_length=100)


def _validate(payload: RecordPayload, db: Session) -> dict:
    if payload.identifier_type not in IDENTIFIER_TYPES:
        raise HTTPException(422, "Invalid identifier type.")
    if payload.identifier_detail not in IDENTIFIER_DETAILS[payload.identifier_type]:
        raise HTTPException(422, "Identifier detail does not match the selected identifier type.")
    if payload.tsp not in TSP_OPTIONS:
        raise HTTPException(422, "Invalid TSP.")
    if payload.action_status not in {"Submitted", "Pending"}:
        raise HTTPException(422, "Action must be Submitted or Pending.")
    if payload.date_from > payload.date_to:
        raise HTTPException(422, "Statement start date must be on or before end date.")
    exists = db.execute(text("""
        SELECT 1 FROM public.requested_data_options
        WHERE category='data_type' AND lower(value)=lower(:value)
    """), {"value": payload.data_type.strip()}).first()
    if not exists:
        raise HTTPException(422, "Select a valid Data Type option.")
    device = (payload.device_name or "").strip() or None
    if device:
        exists = db.execute(text("""
            SELECT 1 FROM public.requested_data_options
            WHERE category='device_name' AND lower(value)=lower(:value)
        """), {"value": device}).first()
        if not exists:
            raise HTTPException(422, "Select a valid Device Name option.")
    return {**payload.model_dump(), "identifier_value": payload.identifier_value.strip(),
            "data_type": payload.data_type.strip(), "device_name": device}


def _record(row) -> dict:
    return {k: (v.isoformat() if isinstance(v, (datetime, date)) else str(v) if k == "id" and v else v)
            for k, v in dict(row).items()}


def _date_filters(requested_from: str | None, requested_to: str | None,
                  statement_from: str | None, statement_to: str | None):
    clauses, params = [], {}
    for name, value, column, op in (
        ("requested_from", requested_from, "requested_at::date", ">="),
        ("requested_to", requested_to, "requested_at::date", "<="),
        ("statement_from", statement_from, "date_to", ">="),
        ("statement_to", statement_to, "date_from", "<="),
    ):
        if value:
            try:
                params[name] = date.fromisoformat(value)
            except ValueError as exc:
                raise HTTPException(422, f"{name} must use YYYY-MM-DD format.") from exc
            clauses.append(f"{column} {op} :{name}")
    if requested_from and requested_to and params["requested_from"] > params["requested_to"]:
        raise HTTPException(422, "Requested date start must be on or before end.")
    if statement_from and statement_to and params["statement_from"] > params["statement_to"]:
        raise HTTPException(422, "Statement date start must be on or before end.")
    return ("WHERE " + " AND ".join(clauses)) if clauses else "", params


@router.get("/options")
def list_options(category: str | None = None, db: Session = Depends(get_db), user=Depends(require_admin_user)):
    if category and category not in OPTION_CATEGORIES:
        raise HTTPException(422, "Unsupported option category.")
    if category:
        rows = db.execute(text("""
            SELECT id, category, value FROM public.requested_data_options
            WHERE category=:category ORDER BY value
        """), {"category": category}).mappings().all()
    else:
        rows = db.execute(text("""
            SELECT id, category, value FROM public.requested_data_options
            ORDER BY category, value
        """)).mappings().all()
    return {"items": [_record(r) for r in rows]}


@router.post("/options", status_code=201)
def add_option(payload: OptionPayload, category: str, db: Session = Depends(get_db), _user=Depends(require_admin_user)):
    if category not in OPTION_CATEGORIES:
        raise HTTPException(422, "Only Data Type and Device Name options can be added.")
    value = payload.value.strip()
    if not value:
        raise HTTPException(422, "Option value cannot be empty.")
    row = db.execute(text("""
        INSERT INTO public.requested_data_options (category, value)
        VALUES (:category, :value)
        ON CONFLICT (category, lower(value)) DO NOTHING
        RETURNING id, category, value
    """), {"category": category, "value": value}).mappings().first()
    if not row:
        db.rollback()
        raise HTTPException(409, "This option already exists.")
    db.commit()
    return _record(row)


@router.get("")
def list_records(requested_from: str | None = None, requested_to: str | None = None,
                 statement_from: str | None = None, statement_to: str | None = None,
                 db: Session = Depends(get_db), _user=Depends(require_admin_user)):
    where, params = _date_filters(requested_from, requested_to, statement_from, statement_to)
    rows = db.execute(text(f"""
        SELECT id, serial_no, requested_at, identifier_type, identifier_detail, identifier_value,
               device_name, data_type, tsp, date_from, date_to, received_date, request_id,
               originator, person_name, remarks, action_status
        FROM public.requested_data_records {where}
        ORDER BY requested_at DESC, serial_no DESC
    """), params).mappings().all()
    return {"items": [_record(r) for r in rows], "count": len(rows)}


@router.post("", status_code=201)
def create_record(payload: RecordPayload, db: Session = Depends(get_db), user=Depends(require_admin_user)):
    values = _validate(payload, db)
    values["created_by"] = user.id
    row = db.execute(text("""
        INSERT INTO public.requested_data_records
        (requested_at, identifier_type, identifier_detail, identifier_value, device_name, data_type,
         tsp, date_from, date_to, received_date, request_id, originator, person_name, remarks,
         action_status, created_by)
        VALUES (:requested_at, :identifier_type, :identifier_detail, :identifier_value, :device_name,
         :data_type, :tsp, :date_from, :date_to, :received_date, :request_id, :originator, :person_name,
         :remarks, :action_status, :created_by)
        RETURNING id, serial_no, requested_at, identifier_type, identifier_detail, identifier_value,
         device_name, data_type, tsp, date_from, date_to, received_date, request_id, originator,
         person_name, remarks, action_status
    """), values).mappings().one()
    db.commit()
    return _record(row)


@router.patch("/{record_id}")
def update_record(record_id: UUID, payload: RecordPayload, db: Session = Depends(get_db), _user=Depends(require_admin_user)):
    values = _validate(payload, db)
    values["id"] = record_id
    row = db.execute(text("""
        UPDATE public.requested_data_records SET requested_at=:requested_at, identifier_type=:identifier_type,
        identifier_detail=:identifier_detail, identifier_value=:identifier_value, device_name=:device_name,
        data_type=:data_type, tsp=:tsp, date_from=:date_from, date_to=:date_to, received_date=:received_date,
        request_id=:request_id, originator=:originator, person_name=:person_name, remarks=:remarks,
        action_status=:action_status, updated_at=now()
        WHERE id=:id
        RETURNING id, serial_no, requested_at, identifier_type, identifier_detail, identifier_value,
        device_name, data_type, tsp, date_from, date_to, received_date, request_id, originator,
        person_name, remarks, action_status
    """), values).mappings().first()
    if not row:
        db.rollback()
        raise HTTPException(404, "Requested data record not found.")
    db.commit()
    return _record(row)


@router.delete("/{record_id}", status_code=204)
def delete_record(record_id: UUID, db: Session = Depends(get_db), _user=Depends(require_admin_user)):
    result = db.execute(text("DELETE FROM public.requested_data_records WHERE id=:id"), {"id": record_id})
    if not result.rowcount:
        db.rollback()
        raise HTTPException(404, "Requested data record not found.")
    db.commit()
    return Response(status_code=204)


def _export_rows(db, requested_from, requested_to, statement_from, statement_to):
    where, params = _date_filters(requested_from, requested_to, statement_from, statement_to)
    return db.execute(text(f"""
        SELECT serial_no, requested_at, identifier_type, identifier_detail, identifier_value,
        device_name, data_type, tsp, date_from, date_to, received_date, request_id, originator,
        person_name, remarks, action_status FROM public.requested_data_records {where}
        ORDER BY requested_at, serial_no
    """), params).mappings().all()


@router.get("/export.csv")
def export_csv(requested_from: str | None = None, requested_to: str | None = None,
               statement_from: str | None = None, statement_to: str | None = None,
               db: Session = Depends(get_db), _user=Depends(require_admin_user)):
    rows = _export_rows(db, requested_from, requested_to, statement_from, statement_to)
    stream = StringIO()
    writer = csv.writer(stream)
    writer.writerow(["S.No", "Requested Date & Time", "Identifier Type", "Identifier Detail",
        "Identifier Value", "Device Name", "Data Type", "TSP", "Date From", "Date To",
        "Received Date", "Request ID", "Originator", "Name", "Remarks", "Action"])
    for row in rows:
        writer.writerow([row[k] for k in ["serial_no", "requested_at", "identifier_type", "identifier_detail",
            "identifier_value", "device_name", "data_type", "tsp", "date_from", "date_to",
            "received_date", "request_id", "originator", "person_name", "remarks", "action_status"]])
    return Response(content="\ufeff" + stream.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="Requested_Data_Records.csv"'})


def _pdf_escape(value):
    return str(value or "").encode("latin-1", "replace").decode("latin-1").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


@router.get("/export.pdf")
def export_pdf(requested_from: str | None = None, requested_to: str | None = None,
               statement_from: str | None = None, statement_to: str | None = None,
               db: Session = Depends(get_db), _user=Depends(require_admin_user)):
    rows = _export_rows(db, requested_from, requested_to, statement_from, statement_to)
    lines = ["REQUESTED DATA RECORDS", f"Requested date: {requested_from or 'All'} to {requested_to or 'All'}",
             f"Statement overlap: {statement_from or 'All'} to {statement_to or 'All'}", "",
             "S.No | Requested | Identifier | Data Type | TSP | Statement | Received | Request ID | Action"]
    lines.extend(f"{r['serial_no']} | {r['requested_at']:%Y-%m-%d %H:%M} | {r['identifier_type']}:{r['identifier_value']} | {r['data_type']} | {r['tsp']} | {r['date_from']} to {r['date_to']} | {r['received_date'] or ''} | {r['request_id'] or ''} | {r['action_status']}" for r in rows)
    pages = [lines[i:i+48] for i in range(0, len(lines), 48)] or [["No records found."]]
    objects, page_ids = [], []
    for i, page in enumerate(pages):
        pid, sid = 4 + i*2, 5 + i*2
        page_ids.append(pid)
        commands = ["BT", "/F1 8 Tf", "35 800 Td", "11 TL"]
        for line in page:
            commands += [f"({_pdf_escape(line[:145])}) Tj", "T*"]
        commands.append("ET")
        stream = "\n".join(commands).encode("latin-1", "replace")
        objects += [f"{pid} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] /Resources << /Font << /F1 3 0 R >> >> /Contents {sid} 0 R >>\nendobj\n".encode(),
                    f"{sid} 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode()+stream+b"\nendstream\nendobj\n"]
    all_objects = [b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        f"2 0 obj\n<< /Type /Pages /Kids [{' '.join(f'{p} 0 R' for p in page_ids)}] /Count {len(page_ids)} >>\nendobj\n".encode(),
        b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"] + objects
    output, offsets = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"), [0]
    for obj in all_objects:
        offsets.append(len(output)); output.extend(obj)
    xref=len(output); output.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]: output.extend(f"{offset:010d} 00000 n \n".encode())
    output.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode())
    return Response(content=bytes(output), media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="Requested_Data_Records.pdf"'})

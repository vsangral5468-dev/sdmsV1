from datetime import date, datetime
from io import BytesIO
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.current_user import get_current_user, get_db

router = APIRouter(prefix="/api/reports/ng-help-desk", tags=["NG Help Desk"])
RESPONSES = {
    "Query": {"Satisfied", "Forward"},
    "Troubleshoot": {"Solved", "Not Solved"},
    "Configure": {"Complete", "Pending"},
    "Request": {"Approved", "Pending"},
    "Other": {"Other"},
}


class HelpDeskPayload(BaseModel):
    occurred_at: datetime
    office_name: str = Field(min_length=1, max_length=500)
    purpose: Literal["Query", "Troubleshoot", "Configure", "Request", "Other"]
    response: str
    remarks: str | None = None


def _validated(payload: HelpDeskPayload) -> dict:
    office_name = payload.office_name.strip()
    if not office_name:
        raise HTTPException(status_code=422, detail="Office name is required.")
    if payload.response not in RESPONSES[payload.purpose]:
        raise HTTPException(status_code=422, detail="Response does not match the selected purpose.")
    return {**payload.model_dump(), "office_name": office_name}


def _row(row) -> dict:
    return {
        "id": str(row["id"]),
        "serial_no": row["serial_no"],
        "occurred_at": row["occurred_at"].isoformat() if row["occurred_at"] else None,
        "office_name": row["office_name"],
        "purpose": row["purpose"],
        "response": row["response"],
        "remarks": row["remarks"],
        "created_by": str(row["created_by"]) if row["created_by"] else None,
    }


def _date_filter(date_from: str | None, date_to: str | None) -> tuple[str, dict]:
    """Build only the date predicates requested, avoiding untyped NULL binds in PostgreSQL."""
    filters = []
    params = {}

    for name, value, operator in (
        ("date_from", date_from, ">="),
        ("date_to", date_to, "<="),
    ):
        if value:
            try:
                params[name] = date.fromisoformat(value)
            except ValueError as exc:
                raise HTTPException(
                    status_code=422,
                    detail=f"{name} must be a valid date in YYYY-MM-DD format.",
                ) from exc
            filters.append(f"occurred_at::date {operator} :{name}")

    if date_from and date_to and params["date_from"] > params["date_to"]:
        raise HTTPException(status_code=422, detail="Start date must be on or before end date.")

    return ("WHERE " + " AND ".join(filters)) if filters else "", params


@router.get("")
def list_entries(
    date_from: str | None = None,
    date_to: str | None = None,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
):
    filters, params = _date_filter(date_from, date_to)
    rows = db.execute(
        text(f"""
            SELECT id, serial_no, occurred_at, office_name, purpose, response, remarks, created_by
            FROM public.ng_help_desk_records
            {filters}
            ORDER BY occurred_at DESC, serial_no DESC
        """),
        params,
    ).mappings().all()
    return {"items": [_row(row) for row in rows], "count": len(rows)}


@router.post("", status_code=201)
def create_entry(
    payload: HelpDeskPayload,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    values = _validated(payload)
    row = db.execute(text("""
        INSERT INTO public.ng_help_desk_records
            (occurred_at, office_name, purpose, response, remarks, created_by, updated_at)
        VALUES (:occurred_at, :office_name, :purpose, :response, :remarks, :created_by, now())
        RETURNING id, serial_no, occurred_at, office_name, purpose, response, remarks, created_by
    """), {**values, "created_by": user.id}).mappings().one()
    db.commit()
    return _row(row)


@router.patch("/{record_id}")
def update_entry(
    record_id: UUID,
    payload: HelpDeskPayload,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
):
    values = _validated(payload)
    row = db.execute(text("""
        UPDATE public.ng_help_desk_records
        SET occurred_at=:occurred_at, office_name=:office_name, purpose=:purpose,
            response=:response, remarks=:remarks, updated_at=now()
        WHERE id=:id
        RETURNING id, serial_no, occurred_at, office_name, purpose, response, remarks, created_by
    """), {**values, "id": record_id}).mappings().first()
    if not row:
        db.rollback()
        raise HTTPException(status_code=404, detail="Help desk record not found.")
    db.commit()
    return _row(row)


@router.delete("/{record_id}", status_code=204)
def delete_entry(
    record_id: UUID,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
):
    result = db.execute(text("DELETE FROM public.ng_help_desk_records WHERE id=:id"), {"id": record_id})
    if result.rowcount == 0:
        db.rollback()
        raise HTTPException(status_code=404, detail="Help desk record not found.")
    db.commit()
    return Response(status_code=204)


def _export_rows(db: Session, date_from: str | None, date_to: str | None):
    filters, params = _date_filter(date_from, date_to)
    return db.execute(
        text(f"""
            SELECT serial_no, occurred_at, office_name, purpose, response, remarks
            FROM public.ng_help_desk_records
            {filters}
            ORDER BY occurred_at, serial_no
        """),
        params,
    ).mappings().all()


@router.get("/export.csv")
def export_csv(
    date_from: str | None = None,
    date_to: str | None = None,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
):
    import csv
    output = BytesIO()
    import io
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(["S.No", "Date & Time", "Office Name", "Purpose", "Response", "Remarks"])
    for row in _export_rows(db, date_from, date_to):
        writer.writerow([row["serial_no"], row["occurred_at"].isoformat(), row["office_name"], row["purpose"], row["response"], row["remarks"] or ""])
    return Response(content="\ufeff" + stream.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="NG_Help_Desk.csv"'})


def _pdf_escape(value: str) -> str:
    return value.encode("latin-1", "replace").decode("latin-1").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _make_pdf(lines: list[str]) -> bytes:
    pages = [lines[i:i + 48] for i in range(0, len(lines), 48)] or [["No records found for this date range."]]
    objects: list[bytes] = []
    page_ids = []
    font_id = 3
    for index, page_lines in enumerate(pages):
        page_id = 4 + index * 2
        stream_id = page_id + 1
        page_ids.append(page_id)
        commands = ["BT", "/F1 9 Tf", "40 800 Td", "12 TL"]
        for line in page_lines:
            commands.append(f"({_pdf_escape(line[:150])}) Tj")
            commands.append("T*")
        commands.append("ET")
        stream = "\n".join(commands).encode("latin-1", "replace")
        objects.extend([
            f"{page_id} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {stream_id} 0 R >>\nendobj\n".encode(),
            f"{stream_id} 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream\nendobj\n",
        ])
    base = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        f"2 0 obj\n<< /Type /Pages /Kids [{' '.join(f'{pid} 0 R' for pid in page_ids)}] /Count {len(page_ids)} >>\nendobj\n".encode(),
        b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    all_objects = base + objects
    result = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for obj in all_objects:
        offsets.append(len(result))
        result.extend(obj)
    xref = len(result)
    result.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        result.extend(f"{offset:010d} 00000 n \n".encode())
    result.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode())
    return bytes(result)


@router.get("/export.pdf")
def export_pdf(
    date_from: str | None = None,
    date_to: str | None = None,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
):
    rows = _export_rows(db, date_from, date_to)
    lines = ["NG HELP DESK REGISTER", f"Date range: {date_from or 'All'} to {date_to or 'All'}", "",
             "S.No | Date & Time | Office | Purpose | Response | Remarks", "-" * 100]
    lines.extend(
        f"{r['serial_no']} | {r['occurred_at'].strftime('%Y-%m-%d %H:%M')} | {r['office_name']} | {r['purpose']} | {r['response']} | {r['remarks'] or ''}"
        for r in rows
    )
    pdf = _make_pdf(lines)
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="NG_Help_Desk.pdf"'})

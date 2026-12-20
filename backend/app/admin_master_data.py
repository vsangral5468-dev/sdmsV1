"""Admin master-data maintenance. Rebuild database only.

Single source of truth for every dropdown used by Office Files, Dak Register,
Drafts, Dispatch and Contacts.

Address rule: Office File numbers are built from the first 3 alphanumerics of
Section + Main Subject Category + Sub Category. This module therefore returns a
`code3` preview for those three tables so the admin can see EST / REC / TRA
before any file is opened.

Document Categories / Document Subcategories are RETIRED. Direct uploads use
the same Subject Categories as files and dak.
"""

import json
import logging
import re
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import get_db
from app.current_user import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/admin/master-data", tags=["Admin Master Data"])

REBUILD_DATABASE = "smartdms_rebuild"
RBAC_TABLES = {"app_roles", "app_permissions"}

BOOLEAN_FIELDS = {"is_active", "is_allowed", "requires_conversion", "is_system_role"}
NUMBER_FIELDS = {"sort_order", "retention_years", "max_size_bytes"}
UUID_FIELDS = {"parent_unit_id", "parent_category_id", "category_id", "section_id"}
CODE_FIELDS = {
    "code",
    "organization_code",
    "rank_code",
    "category_code",
    "unit_code",
    "language_code",
    "action_code",
}
NULLABLE_OPTIONAL = {"description", "parent_unit_id", "parent_category_id"}

UNIT_TYPES = {"MINISTRY", "DIVISION", "DEPARTMENT", "SECTION", "UNIT"}
ENUM_FIELDS = {"unit_type": UNIT_TYPES}

# Tables whose NAME builds the 3-letter file-number code
CODE3_SOURCE = {
    "organization_units": "unit_name",
    "subject_categories": "category_name",
    "subject_subcategories": "subcategory_name",
}

TABLE_CONFIG: dict[str, dict[str, Any]] = {
    # ---- Correspondence ----
    "communication_types": {
        "label": "Communication Types",
        "fields": ["type_name", "code"],
        "required": ["type_name"],
    },
    "delivery_modes": {
        "label": "Delivery Modes",
        "fields": ["mode_name"],
        "required": ["mode_name"],
    },
    "sender_types": {
        "label": "Sender Types",
        "fields": ["type_name"],
        "required": ["type_name"],
    },
    "recipient_types": {
        "label": "Recipient Types",
        "fields": ["type_name"],
        "required": ["type_name"],
    },
    "reply_types": {
        "label": "Reply Types",
        "fields": ["type_name"],
        "required": ["type_name"],
    },
    # ---- Organization & Routing (builds the file number) ----
    "organization_units": {
        "label": "Organization Units",
        "fields": ["unit_code", "unit_name", "unit_type", "parent_unit_id"],
        "required": ["unit_code", "unit_name", "unit_type"],
    },
    "subject_categories": {
        "label": "Subject Categories",
        "fields": ["category_name", "section_id", "parent_category_id", "sort_order"],
        "required": ["category_name", "section_id"],
    },
    "subject_subcategories": {
        "label": "Subject Subcategories",
        "fields": ["subcategory_name", "category_id", "description"],
        "required": ["subcategory_name", "category_id"],
    },
    "priority_levels": {
        "label": "Priority Levels",
        "fields": ["priority_name", "sort_order"],
        "required": ["priority_name"],
    },
    "workflow_actions": {
        "label": "Workflow Actions",
        "fields": ["action_name", "action_code"],
        "required": ["action_name"],
    },
    # ---- Outside bodies & ranks (Pertains To / Sender) ----
    "organizations": {
        "label": "Organizations (Outside Bodies)",
        "fields": ["organization_name", "organization_code"],
        "required": ["organization_name"],
    },
    "ranks": {
        "label": "Ranks",
        "fields": ["rank_name", "rank_code", "sort_order"],
        "required": ["rank_name"],
    },
    # ---- Security & Retention ----
    "security_classifications": {
        "label": "Security Classifications",
        "fields": ["classification_name", "sort_order"],
        "required": ["classification_name"],
    },
    "retention_categories": {
        "label": "Retention Categories",
        "fields": ["category_code", "category_name", "retention_years"],
        "required": ["category_name"],
    },
    # ---- Drafts, Notes & Dispatch ----
    "draft_natures": {
        "label": "Draft Natures",
        "fields": ["nature_name"],
        "required": ["nature_name"],
    },
    "note_types": {
        "label": "Note Types",
        "fields": ["type_name"],
        "required": ["type_name"],
    },
    "dispatch_modes": {
        "label": "Dispatch Modes",
        "fields": ["mode_name"],
        "required": ["mode_name"],
    },
    "signature_methods": {
        "label": "Signature Methods",
        "fields": ["method_name"],
        "required": ["method_name"],
    },
    # ---- System & Configuration ----
    "languages": {
        "label": "Languages",
        "fields": ["language_name", "language_code"],
        "required": ["language_name"],
    },
    "tags": {
        "label": "Tags",
        "fields": ["tag_name", "description"],
        "required": ["tag_name"],
    },
    "document_types": {
        "label": "Document Types",
        "fields": [
            "extension",
            "mime_type",
            "is_allowed",
            "max_size_bytes",
            "requires_conversion",
        ],
        "required": ["extension", "mime_type"],
    },
    "app_permissions": {
        "label": "Permissions",
        "fields": ["permission_code", "permission_name", "description"],
        "required": [],
    },
    "app_roles": {
        "label": "Roles",
        "fields": ["role_code", "role_name", "description", "is_system_role"],
        "required": [],
    },
}


# ------------------------------------------------------------------ guards
def require_admin(db: Session, user: Any) -> None:
    role = db.execute(
        text("SELECT role FROM public.users WHERE id=:uid"), {"uid": user.id}
    ).scalar()
    if role != "admin":
        raise HTTPException(403, "Admin access required for master data management.")


def _require_rebuild(db: Session) -> None:
    current = db.execute(text("SELECT current_database()")).scalar()
    if current != REBUILD_DATABASE:
        raise HTTPException(503, f"Master data is disabled outside {REBUILD_DATABASE}.")


def _audit(
    db: Session,
    user_id: str,
    table: str,
    entity_id: str | None,
    action: str,
    after: dict,
) -> None:
    """Best-effort audit. Never blocks a master-data operation."""
    try:
        db.execute(
            text("""
            INSERT INTO public.master_data_audit
                (actor_user_id, entity_table, entity_id, action, after_data)
            VALUES (:actor, :table, :eid, :action, CAST(:after AS jsonb))
        """),
            {
                "actor": user_id,
                "table": table,
                "eid": entity_id,
                "action": action,
                "after": json.dumps(after, default=str),
            },
        )
    except Exception:
        logger.warning("master_data_audit write skipped for %s/%s", table, action)


def _code3(value: str | None) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]", "", value or "")
    return cleaned[:3].upper()


async def _read_json(request: Request) -> dict[str, Any]:
    try:
        payload = await request.json()
    except ValueError as exc:
        raise HTTPException(400, "Request body must be valid JSON.") from exc
    if not isinstance(payload, dict):
        raise HTTPException(
            422, 'Expected a JSON object, e.g. {"type_name": "Letter", "code": "LTR"}.'
        )
    return payload


def _prepare(
    table_name: str, payload: dict[str, Any], *, creating: bool
) -> dict[str, Any]:
    if table_name not in TABLE_CONFIG:
        raise HTTPException(404, "Unknown master data table")
    if table_name in RBAC_TABLES:
        raise HTTPException(
            403, "Roles and permissions require the dedicated RBAC screen."
        )

    config = TABLE_CONFIG[table_name]
    fields: list[str] = list(config["fields"])
    allowed = set(fields) | {"is_active"}
    unknown = set(payload) - allowed
    if unknown:
        raise HTTPException(400, f"Unsupported fields: {', '.join(sorted(unknown))}")

    values: dict[str, Any] = {}
    for key in fields + ["is_active"]:
        if key not in payload:
            continue
        raw = payload[key]
        blank = raw is None or (isinstance(raw, str) and not raw.strip())

        if blank:
            # Allow explicitly clearing safely-nullable optional fields on update
            if not creating and key in NULLABLE_OPTIONAL:
                values[key] = None
            continue

        if key in BOOLEAN_FIELDS:
            if isinstance(raw, bool):
                values[key] = raw
            elif isinstance(raw, str) and raw.lower() in {"true", "false"}:
                values[key] = raw.lower() == "true"
            else:
                raise HTTPException(422, f"{key} must be true or false.")
        elif key in NUMBER_FIELDS:
            try:
                values[key] = int(raw)
            except (TypeError, ValueError) as exc:
                raise HTTPException(422, f"{key} must be a whole number.") from exc
        elif key in ENUM_FIELDS:
            val = str(raw).strip().upper()
            if val not in ENUM_FIELDS[key]:
                raise HTTPException(
                    422,
                    f"{key} must be one of: {', '.join(sorted(ENUM_FIELDS[key]))}. "
                    f"Sections must use SECTION â€” posts belong in Organization â†’ Posts.",
                )
            values[key] = val
        elif key in CODE_FIELDS:
            values[key] = str(raw).strip().upper()
        else:
            values[key] = str(raw).strip()

    if not values:
        raise HTTPException(400, "No editable fields supplied.")

    if creating:
        missing = [f for f in config.get("required", []) if not values.get(f)]
        if missing:
            raise HTTPException(
                422,
                f"{config['label']}: required field(s) missing â€” {', '.join(m.replace('_', ' ') for m in missing)}.",
            )
    return values


def _select_cols(table_name: str) -> str:
    config = TABLE_CONFIG[table_name]
    parts = ["id::text AS id", "is_active"]
    for field in config["fields"]:
        if field == "is_active":
            continue
        parts.append(
            f'"{field}"::text AS "{field}"' if field in UUID_FIELDS else f'"{field}"'
        )
    return ", ".join(parts)


def _order_col(table_name: str) -> str:
    for field in TABLE_CONFIG[table_name]["fields"]:
        if field.endswith("_name"):
            return f'"{field}"'
    return f'"{TABLE_CONFIG[table_name]["fields"][0]}"'


def _decorate(table_name: str, row: dict) -> dict:
    """Attach the 3-letter code preview for address tables."""
    source = CODE3_SOURCE.get(table_name)
    if source:
        row["code3"] = _code3(row.get(source))
    return row


# ==============================================================================
# SPECIFIC ROUTES â€” MUST BE ABOVE THE DYNAMIC /{table_name} ROUTES
# ==============================================================================


@router.get("/config/tables")
def list_config(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    """Expose the table catalogue so the UI can be driven by the backend."""
    require_admin(db, user)
    _require_rebuild(db)
    return {
        "items": [
            {
                "key": key,
                "label": cfg["label"],
                "fields": cfg["fields"],
                "required": cfg.get("required", []),
                "builds_file_code": key in CODE3_SOURCE,
            }
            for key, cfg in TABLE_CONFIG.items()
            if key not in RBAC_TABLES
        ]
    }


@router.get("/subcategories/list")
def list_all_subcategories(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    category_id: str | None = Query(
        None, description="Optional parent category filter"
    ),
):
    """All subcategories with parent names, optionally filtered by category."""
    require_admin(db, user)
    _require_rebuild(db)
    rows = (
        db.execute(
            text("""
        SELECT sub.id::text AS id, sub.subcategory_name, sub.description,
               sub.category_id::text AS category_id, sub.is_active,
               cat.category_name AS parent_category_name,
               cat.section_id::text AS section_id,
               ou.unit_name AS section_name
        FROM public.subject_subcategories sub
        JOIN public.subject_categories cat ON cat.id::text = sub.category_id::text
        LEFT JOIN public.organization_units ou ON ou.id::text = cat.section_id::text
        WHERE (CAST(:cid AS text) IS NULL OR sub.category_id::text = :cid)
        ORDER BY ou.unit_name, cat.category_name, sub.subcategory_name
    """),
            {"cid": category_id},
        )
        .mappings()
        .all()
    )
    items = [_decorate("subject_subcategories", dict(r)) for r in rows]
    return {"items": items, "count": len(items)}


@router.post("/subcategories/add", status_code=201)
async def add_subcategory(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    """Add a subcategory under a selected main category."""
    require_admin(db, user)
    _require_rebuild(db)
    payload = await _read_json(request)

    category_id = str(payload.get("category_id") or "").strip()
    name = str(payload.get("subcategory_name") or "").strip()
    description = str(payload.get("description") or "").strip() or None

    if not category_id or not name:
        raise HTTPException(422, "category_id and subcategory_name are required.")

    parent = (
        db.execute(
            text(
                "SELECT id::text AS id, category_name FROM public.subject_categories "
                "WHERE id::text=:id AND is_active=true"
            ),
            {"id": category_id},
        )
        .mappings()
        .first()
    )
    if not parent:
        raise HTTPException(422, "Main subject category not found or inactive.")

    try:
        row = (
            db.execute(
                text("""
            INSERT INTO public.subject_subcategories
                (category_id, subcategory_name, description, is_active)
            VALUES (:cid, :name, :desc, true)
            RETURNING id::text AS id, subcategory_name, description, is_active
        """),
                {"cid": category_id, "name": name, "desc": description},
            )
            .mappings()
            .one()
        )
        _audit(
            db,
            str(user.id),
            "subject_subcategories",
            str(row["id"]),
            "CREATE",
            dict(row),
        )
        db.commit()
        return {
            **_decorate("subject_subcategories", dict(row)),
            "status": "added",
            "code3": _code3(name),
        }
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            409, "This subcategory already exists under that category."
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Subcategory insert failed")
        raise HTTPException(
            500, "Subcategory could not be saved. Check backend logs."
        ) from exc


@router.post("/subcategories/{subcategory_id}/deactivate")
def deactivate_subcategory(
    subcategory_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    require_admin(db, user)
    _require_rebuild(db)
    try:
        result = db.execute(
            text(
                "UPDATE public.subject_subcategories SET is_active=false WHERE id::text=:id"
            ),
            {"id": subcategory_id},
        )
        if result.rowcount == 0:
            db.rollback()
            raise HTTPException(404, "Subcategory not found")
        _audit(
            db, str(user.id), "subject_subcategories", subcategory_id, "DEACTIVATE", {}
        )
        db.commit()
        return {"status": "deactivated"}
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(500, "Subcategory could not be deactivated.") from exc


@router.delete("/subcategories/{subcategory_id}")
def delete_subcategory(
    subcategory_id: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
):
    """SOFT delete only.

    Office files reference subcategory_id, so a hard DELETE would orphan files
    and break the EST-REC-TRA address. We deactivate instead.
    """
    require_admin(db, user)
    _require_rebuild(db)
    in_use = db.execute(
        text("SELECT COUNT(*) FROM public.office_files WHERE subcategory_id::text=:id"),
        {"id": subcategory_id},
    ).scalar_one()
    try:
        result = db.execute(
            text(
                "UPDATE public.subject_subcategories SET is_active=false WHERE id::text=:id"
            ),
            {"id": subcategory_id},
        )
        if result.rowcount == 0:
            db.rollback()
            raise HTTPException(404, "Subcategory not found")
        _audit(
            db,
            str(user.id),
            "subject_subcategories",
            subcategory_id,
            "SOFT_DELETE",
            {"in_use_files": int(in_use)},
        )
        db.commit()
        return {
            "status": "deactivated",
            "note": (
                f"Deactivated, not deleted â€” {in_use} office file(s) still reference it."
                if in_use
                else "Deactivated. It no longer appears in dropdowns."
            ),
        }
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(500, "Subcategory could not be removed.") from exc


# ==============================================================================
# DYNAMIC ROUTES â€” MUST STAY AT THE BOTTOM
# ==============================================================================


@router.get("/{table_name}")
def list_data(
    table_name: str,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
    q: str | None = None,
    unit_type: str | None = None,
    limit: int = Query(500, ge=1, le=2000),
    offset: int = Query(0, ge=0),
) -> dict:
    require_admin(db, user)
    _require_rebuild(db)
    if table_name not in TABLE_CONFIG:
        raise HTTPException(404, f"Unknown master data table: {table_name}")

    config = TABLE_CONFIG[table_name]

    extra_where = ""
    params: dict[str, Any] = {
        "q": q or "",
        "pattern": f"%{q or ''}%",
        "limit": limit,
        "offset": offset,
    }
    if (
        table_name == "organization_units"
        and unit_type
        and unit_type.upper() in UNIT_TYPES
    ):
        extra_where = " AND unit_type = :ut"
        params["ut"] = unit_type.upper()

    search_fields = [
        f for f in config["fields"] if f not in UUID_FIELDS and f not in BOOLEAN_FIELDS
    ]
    clauses = (
        " OR ".join(f'"{f}"::text ILIKE :pattern' for f in search_fields) or "false"
    )
    order = _order_col(table_name)

    row_sql = f"""
        SELECT {_select_cols(table_name)}
        FROM public."{table_name}"
        WHERE (CAST(:q AS text) = '' OR {clauses}){extra_where}
        ORDER BY {order} NULLS LAST
        LIMIT :limit OFFSET :offset
    """
    count_sql = f"""
        SELECT COUNT(*) FROM public."{table_name}"
        WHERE (CAST(:q AS text) = '' OR {clauses}){extra_where}
    """

    rows = db.execute(text(row_sql), params).mappings().all()
    total = db.execute(text(count_sql), params).scalar_one()

    return {
        "items": [_decorate(table_name, dict(r)) for r in rows],
        "count": int(total),
        "limit": limit,
        "offset": offset,
    }


@router.post("/{table_name}", status_code=201)
async def create_data(
    table_name: str,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
) -> dict:
    require_admin(db, user)
    _require_rebuild(db)
    values = _prepare(table_name, await _read_json(request), creating=True)
    columns = ", ".join(f'"{k}"' for k in values)
    placeholders = ", ".join(f":{k}" for k in values)
    try:
        new_id = db.execute(
            text(
                f'INSERT INTO public."{table_name}" ({columns}) VALUES ({placeholders}) RETURNING id::text'
            ),
            values,
        ).scalar()
        _audit(db, str(user.id), table_name, str(new_id), "CREATE", values)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            409,
            "Duplicate value or invalid reference. Check unique names/codes and required fields.",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Master-data insert failed for %s", table_name)
        raise HTTPException(
            500, "Database operation failed. Check backend logs."
        ) from exc

    result: dict[str, Any] = {"id": str(new_id), "status": "created"}
    source = CODE3_SOURCE.get(table_name)
    if source:
        result["code3"] = _code3(values.get(source))
    return result


@router.patch("/{table_name}/{item_id}")
async def update_data(
    table_name: str,
    item_id: str,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[Any, Depends(get_current_user)],
) -> dict:
    require_admin(db, user)
    _require_rebuild(db)
    values = _prepare(table_name, await _read_json(request), creating=False)
    assignments = ", ".join(f'"{k}" = :{k}' for k in values)
    params = {**values, "item_id": item_id}
    try:
        result = db.execute(
            text(
                f'UPDATE public."{table_name}" SET {assignments} WHERE id::text = :item_id'
            ),
            params,
        )
        if result.rowcount == 0:
            db.rollback()
            raise HTTPException(404, "Record not found")
        _audit(db, str(user.id), table_name, item_id, "UPDATE", values)
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Duplicate value or invalid reference.") from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Master-data update failed for %s", table_name)
        raise HTTPException(
            500, "Database operation failed. Check backend logs."
        ) from exc
    return {"id": item_id, "status": "updated"}

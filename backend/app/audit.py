from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import inspect
from sqlalchemy.sql.sqltypes import JSON, String, Uuid

from app.models import AuditEvent


def record_audit(
    db,
    *,
    actor,
    action: str,
    entity_type: str,
    entity_id=None,
    details: dict | None = None,
) -> None:
    """Add an audit event to the current transaction; caller commits."""
    columns = {column.key: column for column in inspect(AuditEvent).columns}
    actor_id = getattr(actor, "id", None)
    now = datetime.now(UTC)

    candidates = {
        "user_id": actor_id,
        "actor_id": actor_id,
        "performed_by": actor_id,
        "action": action,
        "event_type": action,
        "entity_type": entity_type,
        "resource_type": entity_type,
        "entity_id": entity_id,
        "resource_id": entity_id,
        "details": details or {},
        "metadata_json": details or {},
        "created_at": now,
        "occurred_at": now,
    }

    values = {}
    for name, value in candidates.items():
        if name not in columns or value is None:
            continue

        column_type = columns[name].type

        if isinstance(column_type, JSON):
            if name in {"details", "metadata_json"}:
                value = details or {}
        elif isinstance(column_type, Uuid):
            if name in {"entity_id", "resource_id"} and value is not None:
                try:
                    value = value if isinstance(value, UUID) else UUID(str(value))
                except (ValueError, TypeError):
                    raise RuntimeError(f"Audit field {name} requires a UUID value.")
        elif isinstance(column_type, String):
            if name in {"entity_id", "resource_id"} and value is not None:
                value = str(value)
            elif name in {"details", "metadata_json"}:
                import json

                value = json.dumps(value, sort_keys=True, default=str)

        values[name] = value

    if not any(key in values for key in ("action", "event_type")):
        raise RuntimeError("AuditEvent has no recognized action field.")

    missing = [
        name
        for name, column in columns.items()
        if name not in values
        and not column.nullable
        and column.default is None
        and column.server_default is None
        and not column.primary_key
        and not column.autoincrement
    ]

    if missing:
        raise RuntimeError(
            "AuditEvent requires explicit field mapping for: " + ", ".join(missing)
        )

    db.add(AuditEvent(**values))

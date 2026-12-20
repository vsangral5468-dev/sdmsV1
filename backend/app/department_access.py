from fastapi import HTTPException


def ensure_document_department_access(user, document) -> None:
    """Fail closed when department scope cannot be verified."""
    role = str(getattr(user, "role", "")).strip().lower()

    if role == "admin":
        return

    user_department = getattr(user, "department_id", None)
    document_department = getattr(document, "department_id", None)

    if user_department is None or document_department is None:
        raise HTTPException(
            status_code=403,
            detail="Department access cannot be verified.",
        )

    if str(user_department) != str(document_department):
        raise HTTPException(
            status_code=403,
            detail="You do not have access to this department's document.",
        )


def ensure_document_read_access(user, document) -> None:
    role = str(getattr(user, "role", "")).strip().lower()

    if role not in {"admin", "department_user", "viewer"}:
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to read documents.",
        )

    ensure_document_department_access(user, document)

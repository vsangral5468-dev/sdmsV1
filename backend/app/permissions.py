from collections.abc import Callable

from fastapi import Depends, HTTPException, status
from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from app.auth import get_db
from app.current_user import get_current_user


def require_permissions(*permission_codes: str) -> Callable:
    required = {code.strip() for code in permission_codes if code.strip()}
    if not required:
        raise ValueError("At least one permission code must be specified.")

    permission_query = text(
        """
        SELECT DISTINCT p.permission_code
        FROM public.user_roles AS ur
        JOIN public.app_roles AS r
          ON r.id = ur.role_id AND r.is_active = TRUE
        JOIN public.role_permissions AS rp
          ON rp.role_id = r.id
        JOIN public.app_permissions AS p
          ON p.id = rp.permission_id AND p.is_active = TRUE
        JOIN public.users AS u
          ON u.id = ur.user_id AND u.is_active = TRUE
        WHERE ur.user_id = :user_id
          AND p.permission_code IN :required_codes
        """
    ).bindparams(bindparam("required_codes", expanding=True))

    def permission_checker(
        user=Depends(get_current_user),
        db: Session = Depends(get_db),
    ):
        granted = set(
            db.execute(
                permission_query,
                {"user_id": user.id, "required_codes": sorted(required)},
            ).scalars().all()
        )
        if not required.issubset(granted):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have the required permission.",
            )
        return user

    return permission_checker


def require_roles(*allowed_roles: str) -> Callable:
    allowed = {role.strip().lower() for role in allowed_roles if role.strip()}

    def role_checker(user=Depends(get_current_user), db: Session = Depends(get_db)):
        assigned = set(
            db.execute(
                text(
                    """
                    SELECT LOWER(r.role_code)
                    FROM public.user_roles AS ur
                    JOIN public.app_roles AS r
                      ON r.id = ur.role_id AND r.is_active = TRUE
                    JOIN public.users AS u
                      ON u.id = ur.user_id AND u.is_active = TRUE
                    WHERE ur.user_id = :user_id
                    """
                ),
                {"user_id": user.id},
            ).scalars().all()
        )
        if "system_admin" in assigned:
            assigned.add("admin")

        # Compatibility for accounts not yet assigned an RBAC role.
        if not assigned:
            legacy_role = db.execute(
                text(
                    """
                    SELECT LOWER(role)
                    FROM public.users
                    WHERE id = :user_id AND is_active = TRUE
                    """
                ),
                {"user_id": user.id},
            ).scalar_one_or_none()
            if legacy_role:
                assigned.add(legacy_role)

        if not allowed.intersection(assigned):
            raise HTTPException(status_code=403, detail="Role not allowed.")
        return user

    return role_checker


require_admin = require_roles("admin")
require_department_user = require_roles("admin", "employee")
require_document_reader = require_permissions("dak.read")

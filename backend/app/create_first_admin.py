from getpass import getpass
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.database import SessionLocal
from app.security import hash_password


def main() -> None:
    username = input("First administrator username: ").strip()
    email = input("Administrator email: ").strip().lower()
    display_name = input("Administrator full name: ").strip()
    if not username or not email or not display_name:
        raise SystemExit("Username, email, and full name are required.")

    password = getpass("New administrator password (minimum 12 characters): ")
    confirmation = getpass("Confirm password: ")
    if password != confirmation:
        raise SystemExit("Passwords do not match.")
    try:
        password_hash = hash_password(password)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

    user_id = uuid4()
    db = SessionLocal()
    try:
        # Refuse to run against any database other than the rebuild target.
        database_name = db.execute(text("SELECT current_database()")).scalar_one()
        if database_name != "smartdms_rebuild":
            raise SystemExit(
                f"Safety guard: connected to {database_name!r}; expected "
                "'smartdms_rebuild'. No account was created."
            )

        # Transaction-level lock prevents two simultaneous bootstrap attempts.
        db.execute(text("SELECT pg_advisory_xact_lock(721904221, 1)"))

        # Refuse bootstrap if any active user exists, regardless of role.
        active_count = db.execute(
            text("SELECT COUNT(*) FROM public.users WHERE is_active = TRUE")
        ).scalar_one()
        if active_count:
            raise SystemExit(
                "Bootstrap refused: an active user already exists. "
                "Use an authorized account-management workflow."
            )

        admin_role = db.execute(
            text("""
                SELECT id FROM public.app_roles
                WHERE role_code = 'SYSTEM_ADMIN' AND is_active = TRUE
            """)
        ).scalar_one_or_none()
        if admin_role is None:
            raise SystemExit("Active SYSTEM_ADMIN role not found; no user created.")

        # Fail closed if SYSTEM_ADMIN has no active permissions.
        permission_count = db.execute(
            text("""
                SELECT COUNT(*)
                FROM public.role_permissions rp
                JOIN public.app_permissions p
                  ON p.id = rp.permission_id AND p.is_active = TRUE
                WHERE rp.role_id = :role_id
            """),
            {"role_id": admin_role},
        ).scalar_one()
        if not permission_count:
            raise SystemExit(
                "SYSTEM_ADMIN has no active permissions; run and verify the "
                "approved role-permission setup first."
            )

        db.execute(
            text("""
                INSERT INTO public.users
                    (id, username, email, password_hash, display_name, role,
                     is_active, created_at, failed_login_attempts, updated_at)
                VALUES
                    (:id, :username, :email, :password_hash, :display_name,
                     'admin', TRUE, now(), 0, now())
            """),
            {
                "id": user_id,
                "username": username,
                "email": email,
                "password_hash": password_hash,
                "display_name": display_name,
            },
        )
        db.execute(
            text("""
                INSERT INTO public.user_roles
                    (user_id, role_id, assigned_by_user_id, assigned_at)
                VALUES (:user_id, :role_id, :user_id, now())
            """),
            {"user_id": user_id, "role_id": admin_role},
        )
        db.commit()
    except SystemExit:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise SystemExit(
            "Bootstrap failed due to a unique constraint. No account was created; "
            "check username/email uniqueness."
        ) from exc
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    print("First administrator created.")
    print(f"Username: {username}")
    print("Role assigned: SYSTEM_ADMIN")
    print("Password stored as a secure hash; it was not printed.")


if __name__ == "__main__":
    main()

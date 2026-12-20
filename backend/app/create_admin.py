from getpass import getpass

from pwdlib import PasswordHash
from sqlalchemy.exc import IntegrityError

from app.database import SessionLocal
from app.models import User

hasher = PasswordHash.recommended()


def main():
    columns = {column.key: column for column in User.__table__.columns}
    attributes = set(User.__mapper__.attrs.keys())

    def find_field(*names):
        return next(
            (name for name in names if name in columns and name in attributes),
            None,
        )

    username_field = find_field("username", "user_name", "login")
    password_field = find_field("password_hash", "hashed_password", "password_digest")
    email_field = find_field("email", "email_address")
    name_field = find_field("full_name", "display_name", "name")
    role_field = find_field("role", "user_role")
    active_field = find_field("is_active", "active")

    if not username_field or not password_field or not role_field:
        raise RuntimeError(
            "User model is missing a supported username, password-hash, "
            "or role field. No account was created."
        )

    username = input("Administrator username: ").strip()
    if not username:
        raise ValueError("Username cannot be empty.")

    values = {username_field: username}

    if email_field:
        email_column = columns[email_field]
        if email_column.nullable or email_column.default is not None:
            email = input(
                "Administrator email (optional, press Enter to skip): "
            ).strip()
            if email:
                values[email_field] = email
        else:
            # Internal placeholder only; email is not used for login.
            values[email_field] = f"{username.lower()}@smartdms.invalid"

    if name_field:
        full_name = input("Administrator full name: ").strip()
        if full_name:
            values[name_field] = full_name

    password = getpass("New administrator password: ")
    confirmation = getpass("Confirm password: ")

    if password != confirmation:
        raise ValueError("Passwords do not match.")
    if len(password) < 12:
        raise ValueError("Use a password of at least 12 characters.")

    values[password_field] = hasher.hash(password)

    role_column = columns[role_field]
    enum_class = getattr(role_column.type, "enum_class", None)

    if enum_class:
        admin_role = next(
            (
                member
                for member in enum_class
                if member.name.lower() == "admin"
                or str(member.value).lower() == "admin"
            ),
            None,
        )
        if admin_role is None:
            raise RuntimeError(
                "The role enum has no admin value. No account was created."
            )
        values[role_field] = admin_role
    else:
        values[role_field] = "admin"

    if active_field:
        values[active_field] = True

    # Refuse to guess values for other required database columns.
    missing = []
    for key, column in columns.items():
        if key in values or column.primary_key:
            continue
        if column.nullable or column.default is not None:
            continue
        if column.server_default is not None:
            continue
        missing.append(key)

    if missing:
        raise RuntimeError(
            "Additional required User fields need explicit handling: "
            + ", ".join(missing)
            + ". No account was created."
        )

    db = SessionLocal()
    try:
        user = User(**values)
        db.add(user)
        db.commit()
        print("Administrator created successfully.")
        print("Username:", username)
        print("Role: admin")
        print("Password was hashed before storage.")
    except IntegrityError:
        db.rollback()
        print(
            "Account not created: a unique field may already exist. "
            "Choose a different username/email or inspect the database."
        )
        raise
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()

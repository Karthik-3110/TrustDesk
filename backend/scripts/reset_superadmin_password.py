r"""Server-side emergency password reset for the independent TrustDesk Super Admin.

Usage (requires authorized shell access to the backend environment):
    cd backend
    .\.venv\Scripts\python.exe scripts/reset_superadmin_password.py

Security guarantees:
- Reads the new password securely via getpass (never echoed, logged, or passed on CLI args).
- Validates the password policy (min 16 characters, not weak/common).
- Replaces the stored Argon2id password hash on the singleton record (id = 1).
- Revokes all active Super Admin sessions immediately.
- Records an audit log entry (`superadmin.password_reset`).
"""
import getpass
import sys
from datetime import UTC, datetime
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from argon2.exceptions import HashingError
from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError

from app.core.superadmin import (
    hash_password,
    revoke_all_superadmin_sessions,
    validate_superadmin_password,
)
from app.db.database import SessionLocal
from app.db.models import PlatformAdmin
from app.services.audit_service import record_audit_event


def main() -> int:
    password = getpass.getpass("New Super Admin password (min 16 chars): ")
    confirm = getpass.getpass("Confirm new Super Admin password: ")

    if password != confirm:
        print("Error: Password and confirmation do not match.", file=sys.stderr)
        return 1

    try:
        validate_superadmin_password(password)
    except HTTPException as exc:
        print(f"Error: {exc.detail}", file=sys.stderr)
        return 1

    db = SessionLocal()
    try:
        admin = db.query(PlatformAdmin).filter(PlatformAdmin.id == 1).first()
        now = datetime.now(UTC)
        if admin is None:
            admin = PlatformAdmin(
                id=1,
                password_hash=hash_password(password),
                created_at=now,
                updated_at=now,
            )
            db.add(admin)
            action = "superadmin.initialized_via_cli"
        else:
            admin.password_hash = hash_password(password)
            admin.updated_at = now
            action = "superadmin.password_reset"

        revoked_count = revoke_all_superadmin_sessions(db)
        record_audit_event(
            db,
            tenant_id=None,
            actor_user_id=None,
            action=action,
            entity_type="platform_admin",
            entity_id="1",
            details={"actor": "server_cli", "revoked_sessions": revoked_count},
        )
        db.commit()
        print(
            f"Super Admin password updated successfully. Revoked {revoked_count} active session(s)."
        )
        return 0
    except (SQLAlchemyError, HashingError) as exc:
        db.rollback()
        print(f"Error: Failed to reset Super Admin password ({type(exc).__name__}).", file=sys.stderr)
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())

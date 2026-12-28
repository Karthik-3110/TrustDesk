import hashlib
import logging
import secrets
import time
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from threading import Lock

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.database import get_db
from app.db.models import PlatformAdmin, PlatformAdminSession

logger = logging.getLogger("trustdesk.superadmin")

SUPERADMIN_TOKEN_HEADER = "X-SuperAdmin-Token"
MIN_PASSWORD_LENGTH = 16
MAX_PASSWORD_LENGTH = 256

# Argon2id password hasher (established memory-hard default parameters)
_hasher = PasswordHasher()

# Common weak passwords / passphrases rejected on setup & reset
_COMMON_PASSWORDS = {
    "passwordpassword",
    "1234567890123456",
    "administrator123",
    "superadmin123456",
    "trustdeskadmin12",
    "qwertyuiopasdfgh",
    "letmeinletmein12",
    "adminadminadmin1",
    "changemechangeme",
    "passphrase123456",
}


class _AttemptLimiter:
    """In-memory per-IP rate limiter & progressive lockout for Super Admin auth."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._attempts: OrderedDict[str, list[float]] = OrderedDict()
        self._failures: OrderedDict[str, tuple[int, float]] = OrderedDict()

    def reset(self) -> None:
        with self._lock:
            self._attempts.clear()
            self._failures.clear()

    def check_rate_limit(self, key: str, *, max_requests: int = 10, window_seconds: int = 60) -> None:
        now = time.monotonic()
        with self._lock:
            # Check active lockout first
            fail_count, locked_until = self._failures.get(key, (0, 0.0))
            if locked_until > now:
                wait = max(1, int(locked_until - now))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Too many failed attempts. Try again in {wait} seconds.",
                )

            timestamps = [t for t in self._attempts.get(key, []) if now - t < window_seconds]
            if len(timestamps) >= max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please wait a minute and try again.",
                )
            timestamps.append(now)
            self._attempts[key] = timestamps
            self._attempts.move_to_end(key)
            if len(self._attempts) > 5000:
                self._attempts.popitem(last=False)

    def record_failure(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            count, _ = self._failures.get(key, (0, 0.0))
            count += 1
            locked_until = 0.0
            if count >= 5:
                # Progressive lockout: 30s, 60s, 120s, 240s, capped at 900s
                delay = min(900, 30 * (2 ** min(count - 5, 5)))
                locked_until = now + delay
            self._failures[key] = (count, locked_until)
            self._failures.move_to_end(key)
            if len(self._failures) > 5000:
                self._failures.popitem(last=False)

    def record_success(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)


attempt_limiter = _AttemptLimiter()


def client_key(request: Request, bucket: str) -> str:
    host = request.client.host if request.client else "unknown"
    return f"{bucket}:{host}"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, candidate: str) -> bool:
    try:
        return _hasher.verify(password_hash, candidate)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def validate_superadmin_password(password: str) -> None:
    if not isinstance(password, str):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A valid password is required.",
        )
    if len(password) < MIN_PASSWORD_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Administrator password must be at least {MIN_PASSWORD_LENGTH} characters long.",
        )
    if len(password) > MAX_PASSWORD_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Administrator password must not exceed {MAX_PASSWORD_LENGTH} characters.",
        )
    if password.strip() == "":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Administrator password cannot be blank or whitespace only.",
        )
    normalized = password.strip().lower()
    if normalized in _COMMON_PASSWORDS or len(set(password)) < 5:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Password is too weak or commonly used. Choose a stronger passphrase.",
        )


def _hash_session_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def is_superadmin_initialized(db: Session) -> bool:
    return db.query(PlatformAdmin.id).filter(PlatformAdmin.id == 1).first() is not None


def cleanup_expired_sessions(db: Session) -> int:
    """Remove expired or revoked temporary sessions to keep storage clean."""
    cutoff = datetime.now(timezone.utc)
    deleted = (
        db.query(PlatformAdminSession)
        .filter(
            (PlatformAdminSession.expires_at <= cutoff)
            | (PlatformAdminSession.revoked_at.is_not(None))
        )
        .delete(synchronize_session=False)
    )
    return int(deleted or 0)


def create_superadmin_session(
    db: Session,
    *,
    request: Request,
    response: Response,
) -> tuple[PlatformAdminSession, str]:
    """
    Create a temporary, non-persistent, server-side revocable session.
    No cookies are set — the raw opaque token is returned once and kept
    exclusively in frontend memory; only its SHA-256 hash is stored in DB.
    """
    cleanup_expired_sessions(db)
    raw_token = secrets.token_urlsafe(48)
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=settings.admin_session_seconds)

    session = PlatformAdminSession(
        token_hash=_hash_session_token(raw_token),
        csrf_token=secrets.token_hex(16),
        created_at=now,
        last_activity_at=now,
        expires_at=expires_at,
        revoked_at=None,
        ip_address=(request.client.host if request.client else None),
        user_agent=(request.headers.get("user-agent") or "")[:255] or None,
    )
    db.add(session)
    db.flush()
    response.headers["Cache-Control"] = "no-store"
    return session, raw_token


def revoke_session(db: Session, session: PlatformAdminSession) -> None:
    session.revoked_at = datetime.now(timezone.utc)


def revoke_session_by_raw_token(db: Session, raw_token: str | None) -> bool:
    if not raw_token or not raw_token.strip():
        return False
    token_hash = _hash_session_token(raw_token.strip())
    session = (
        db.query(PlatformAdminSession)
        .filter(
            PlatformAdminSession.token_hash == token_hash,
            PlatformAdminSession.revoked_at.is_(None),
        )
        .first()
    )
    if session is None:
        return False
    session.revoked_at = datetime.now(timezone.utc)
    return True


def revoke_all_superadmin_sessions(db: Session) -> int:
    now = datetime.now(timezone.utc)
    updated = (
        db.query(PlatformAdminSession)
        .filter(PlatformAdminSession.revoked_at.is_(None))
        .update({"revoked_at": now}, synchronize_session=False)
    )
    return int(updated or 0)


def _unauthorized_admin(detail: str = "Super Admin authentication is required.") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"Cache-Control": "no-store"},
    )


def require_superadmin(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> PlatformAdminSession:
    """
    Strictly independent temporary Super Admin authentication guard.
    - Reads ONLY the `X-SuperAdmin-Token` header held in frontend memory.
    - NEVER accepts cookies or Firebase Bearer tokens.
    - Validates server-side revocation, 30-min max lifetime, and 5-min idle timeout.
    """
    response.headers["Cache-Control"] = "no-store"
    raw_token = request.headers.get(SUPERADMIN_TOKEN_HEADER)
    if not raw_token or not raw_token.strip():
        raise _unauthorized_admin()

    token_hash = _hash_session_token(raw_token.strip())
    session = (
        db.query(PlatformAdminSession)
        .filter(PlatformAdminSession.token_hash == token_hash)
        .first()
    )
    if session is None or session.revoked_at is not None:
        raise _unauthorized_admin("Super Admin session is invalid or revoked.")

    now = datetime.now(timezone.utc)
    if session.expires_at <= now:
        session.revoked_at = now
        db.commit()
        raise _unauthorized_admin("Super Admin session has expired.")

    idle_deadline = session.last_activity_at + timedelta(seconds=settings.admin_idle_seconds)
    if idle_deadline <= now:
        session.revoked_at = now
        db.commit()
        raise _unauthorized_admin("Super Admin session timed out due to inactivity.")

    session.last_activity_at = now
    db.commit()
    return session

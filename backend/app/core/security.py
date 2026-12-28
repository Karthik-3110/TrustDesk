import logging
import time
from dataclasses import dataclass

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from firebase_admin import auth as firebase_auth
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.firebase import (
    FirebaseConfigError,
    FirebaseServiceUnavailableError,
    verify_firebase_id_token,
)
from app.db.database import get_db
from app.db.models import PlatformAdmin, User
from app.services.audit_service import record_audit_event

logger = logging.getLogger("trustdesk.security")
bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class FirebaseClaims:
    uid: str
    email: str
    email_verified: bool
    name: str | None = None
    picture: str | None = None
    auth_provider: str | None = None
    authenticated_at: int = 0
    second_factor: str | None = None


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_firebase_claims(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> FirebaseClaims:
    """Extract and independently verify the Firebase ID token from Authorization Bearer."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized("Missing or invalid Authorization header.")

    token = credentials.credentials.strip()
    if not token:
        raise _unauthorized("Missing Firebase ID token.")

    try:
        decoded = verify_firebase_id_token(token)
    except (FirebaseConfigError, FirebaseServiceUnavailableError) as exc:
        logger.error("Firebase verification unavailable: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Sign-in verification is unavailable. Please try again later.",
        ) from exc
    except firebase_auth.ExpiredIdTokenError as exc:
        logger.info("Rejected expired Firebase ID token.")
        raise _unauthorized("Firebase ID token has expired.") from exc
    except firebase_auth.RevokedIdTokenError as exc:
        logger.warning("Rejected revoked Firebase ID token.")
        raise _unauthorized("Firebase ID token has been revoked.") from exc
    except firebase_auth.InvalidIdTokenError as exc:
        msg = str(exc)
        if 'incorrect "aud"' in msg or 'incorrect "iss"' in msg:
            logger.error(
                "Firebase project mismatch detected during token verification."
            )
            raise _unauthorized(
                "Firebase token does not match the configured TrustDesk project."
            ) from exc
        logger.warning("Rejected invalid Firebase ID token.")
        raise _unauthorized("Invalid Firebase ID token.") from exc
    except Exception as exc:
        logger.exception("Unexpected error during Firebase token verification.")
        raise _unauthorized("Could not verify Firebase ID token.") from exc

    uid = decoded.get("uid") or decoded.get("sub")
    email = decoded.get("email")
    email_verified = bool(decoded.get("email_verified", False))
    name = decoded.get("name")
    picture = decoded.get("picture")
    firebase_info = decoded.get("firebase")
    sign_in_provider = (
        firebase_info.get("sign_in_provider")
        if isinstance(firebase_info, dict)
        else None
    )

    if not uid or not email:
        logger.warning("Firebase token missing required uid or email claim.")
        raise _unauthorized("Firebase token is missing required identity claims.")

    return FirebaseClaims(
        uid=str(uid),
        authenticated_at=int(decoded.get("auth_time", 0)),
        second_factor=(firebase_info or {}).get("sign_in_second_factor"),
        email=str(email).strip().lower(),
        email_verified=email_verified,
        name=str(name).strip() if name else None,
        picture=str(picture).strip() if picture else None,
        auth_provider=str(sign_in_provider).strip() if sign_in_provider else None,
    )


def get_verified_firebase_claims(
    claims: FirebaseClaims = Depends(get_firebase_claims),
) -> FirebaseClaims:
    """Ensure the authenticated Firebase identity has a verified email address."""
    if not claims.email_verified:
        logger.info("Blocked unverified email login attempt for uid=%s.", claims.uid)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email address must be verified before accessing TrustDesk.",
        )
    return claims


def get_current_user(
    claims: FirebaseClaims = Depends(get_verified_firebase_claims),
    db: Session = Depends(get_db),
) -> User:
    """Resolve the verified Firebase identity to an active PostgreSQL User record."""
    try:
        user = db.query(User).filter(User.firebase_uid == claims.uid).first()
    except SQLAlchemyError as exc:
        logger.error("Database unavailable while loading user profile: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while loading user profile.",
        ) from exc

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Synchronized user profile not found.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is currently deactivated.",
        )

    return user


def get_optional_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    """
    Resolve an optional Bearer token for public endpoints that behave differently
    for anonymous visitors vs authenticated outsiders. Invalid tokens are treated
    conservatively as anonymous rather than trusting unverified claims.
    """
    if credentials is None or credentials.scheme.lower() != "bearer":
        return None
    token = credentials.credentials.strip()
    if not token:
        return None
    try:
        decoded = verify_firebase_id_token(token)
        uid = decoded.get("uid") or decoded.get("sub")
        email_verified = bool(decoded.get("email_verified", False))
        if not uid or not email_verified:
            return None
        user = db.query(User).filter(User.firebase_uid == str(uid)).first()
        if user is None or not user.is_active:
            return None
        return user
    except Exception:
        return None


def is_user_platform_admin(db: Session, user: User) -> bool:
    """
    Determine whether the user is the designated Super Admin.
    When TRUSTDESK_SUPERADMIN_FIREBASE_UID is configured, only that exact
    Firebase UID is granted Super Admin access.
    """
    if settings.superadmin_firebase_uid:
        return user.firebase_uid == settings.superadmin_firebase_uid

    try:
        return (
            db.query(PlatformAdmin.id)
            .filter(PlatformAdmin.user_id == user.id)
            .first()
            is not None
        )
    except SQLAlchemyError as exc:
        logger.error(
            "Database unavailable checking platform admin status: %s",
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while verifying platform administrator status.",
        ) from exc


def require_platform_admin(
    claims: FirebaseClaims = Depends(get_verified_firebase_claims),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    """Restrict access strictly to the designated Super Admin."""
    if not is_user_platform_admin(db, current_user):
        record_audit_event(db, tenant_id=None, actor_user_id=current_user.id, action="admin.denied",
                           entity_type="user", entity_id=current_user.id)
        db.commit()
        logger.warning(
            "Blocked unauthorized platform-admin access attempt by user=%s.",
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform administrator privileges are required.",
        )
    if settings.app_env == "production" and time.time() - claims.authenticated_at > settings.admin_session_seconds:
        raise _unauthorized("Your administrator session expired. Sign in again.")
    if settings.require_admin_mfa and not claims.second_factor:
        raise HTTPException(403, "Enroll an authenticator in Profile and sign in again.")
    return current_user

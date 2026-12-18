import logging
from dataclasses import dataclass

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from firebase_admin import auth as firebase_auth
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.firebase import (
    FirebaseConfigError,
    FirebaseServiceUnavailableError,
    verify_firebase_id_token,
)
from app.db.database import get_db
from app.db.models import User

logger = logging.getLogger("trustdesk.security")
bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class FirebaseClaims:
    uid: str
    email: str
    email_verified: bool
    name: str | None = None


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
            detail=str(exc),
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

    if not uid or not email:
        logger.warning("Firebase token missing required uid or email claim.")
        raise _unauthorized("Firebase token is missing required identity claims.")

    return FirebaseClaims(
        uid=str(uid),
        email=str(email).strip().lower(),
        email_verified=email_verified,
        name=str(name).strip() if name else None,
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
        raise _unauthorized("User session is not synchronized. Please sign in again.")

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is currently deactivated.",
        )

    return user

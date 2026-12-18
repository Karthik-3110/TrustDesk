import logging

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import FirebaseClaims
from app.db.models import User

logger = logging.getLogger("trustdesk.auth")


def _resolve_full_name(claims: FirebaseClaims) -> str:
    if claims.name and claims.name.strip():
        return claims.name.strip()[:150]
    local_part = claims.email.split("@", 1)[0].strip()
    return (local_part or "TrustDesk User")[:150]


def sync_user_from_firebase(db: Session, claims: FirebaseClaims) -> User:
    """
    Find or create a PostgreSQL User record keyed by Firebase UID.
    Handles concurrent logins safely and never overwrites roles or memberships.
    """
    try:
        existing_user = (
            db.query(User).filter(User.firebase_uid == claims.uid).first()
        )
    except SQLAlchemyError as exc:
        logger.error("PostgreSQL query failed during auth sync: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while querying user profile.",
        ) from exc

    if existing_user is not None:
        if not existing_user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your account is currently deactivated.",
            )

        changed = False
        if claims.email_verified and not existing_user.email_verified:
            existing_user.email_verified = True
            changed = True

        if claims.name and claims.name.strip():
            resolved = claims.name.strip()[:150]
            if existing_user.full_name != resolved:
                existing_user.full_name = resolved
                changed = True

        if claims.email != existing_user.email:
            email_owner = (
                db.query(User)
                .filter(User.email == claims.email, User.id != existing_user.id)
                .first()
            )
            if email_owner is not None:
                logger.warning(
                    "Email conflict during profile sync for uid=%s.", claims.uid
                )
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Email address is already associated with another account.",
                )
            existing_user.email = claims.email
            existing_user.email_verified = claims.email_verified
            changed = True

        if changed:
            try:
                db.commit()
                db.refresh(existing_user)
            except IntegrityError as exc:
                db.rollback()
                logger.warning("IntegrityError updating user uid=%s.", claims.uid)
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="User profile update conflicted with an existing record.",
                ) from exc
            except SQLAlchemyError as exc:
                db.rollback()
                logger.error("Database error updating user uid=%s: %s", claims.uid, type(exc).__name__)
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Database error while updating user profile.",
                ) from exc

        return existing_user

    # Prevent silent account linking across different Firebase UIDs sharing an email
    try:
        email_conflict = db.query(User).filter(User.email == claims.email).first()
    except SQLAlchemyError as exc:
        logger.error("PostgreSQL email uniqueness check failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while validating email uniqueness.",
        ) from exc

    if email_conflict is not None:
        logger.warning(
            "Duplicate email identity conflict for uid=%s.", claims.uid
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists under a different sign-in identity.",
        )

    new_user = User(
        firebase_uid=claims.uid,
        full_name=_resolve_full_name(claims),
        email=claims.email,
        email_verified=claims.email_verified,
        is_active=True,
    )

    try:
        db.add(new_user)
        db.commit()
        db.refresh(new_user)
        logger.info("Created new PostgreSQL user id=%s for uid=%s.", new_user.id, claims.uid)
        return new_user
    except IntegrityError:
        db.rollback()
        # Handle concurrent first-login race condition cleanly
        concurrent_user = (
            db.query(User).filter(User.firebase_uid == claims.uid).first()
        )
        if concurrent_user is not None:
            return concurrent_user
        logger.warning("IntegrityError creating user uid=%s.", claims.uid)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User account already exists.",
        )
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error creating user uid=%s: %s", claims.uid, type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database error while creating user profile.",
        ) from exc

import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import (
    FirebaseClaims,
    get_current_user,
    get_verified_firebase_claims,
    is_user_platform_admin,
)
from app.db.database import get_db
from app.db.models import User
from app.services.auth_service import sync_user_from_firebase

logger = logging.getLogger("trustdesk.api.auth")
router = APIRouter(prefix="/api/auth", tags=["auth"])


class UserProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    firebase_uid: str
    full_name: str
    email: str
    email_verified: bool
    is_active: bool
    is_platform_admin: bool = False
    created_at: datetime
    profile_picture: str | None = None
    auth_provider: str | None = None


class UserProfileUpdateRequest(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=150)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Full name cannot be empty.")
        return cleaned


def _serialize_profile(
    user: User, claims: FirebaseClaims, db: Session
) -> UserProfileResponse:
    return UserProfileResponse(
        id=user.id,
        firebase_uid=user.firebase_uid,
        full_name=user.full_name,
        email=user.email,
        email_verified=user.email_verified,
        is_active=user.is_active,
        is_platform_admin=is_user_platform_admin(db, user.id),
        created_at=user.created_at,
        profile_picture=claims.picture,
        auth_provider=claims.auth_provider,
    )


@router.post("/session", response_model=UserProfileResponse)
def establish_session(
    claims: FirebaseClaims = Depends(get_verified_firebase_claims),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    """
    Verify the Firebase ID token and synchronize the user with PostgreSQL.
    Creates the user on first verified login or returns the existing record.
    """
    try:
        user = sync_user_from_firebase(db, claims)
        return _serialize_profile(user, claims, db)
    except HTTPException:
        raise
    except Exception:
        logger.exception("Unexpected error during /api/auth/session synchronization.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error while establishing session.",
        )


@router.get("/me", response_model=UserProfileResponse)
def get_me(
    claims: FirebaseClaims = Depends(get_verified_firebase_claims),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    """Return the currently authenticated and synchronized user's profile."""
    return _serialize_profile(current_user, claims, db)


@router.patch("/me", response_model=UserProfileResponse)
def update_me(
    payload: UserProfileUpdateRequest,
    claims: FirebaseClaims = Depends(get_verified_firebase_claims),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    """Update supported profile fields (full_name only) for the authenticated user."""
    if current_user.full_name != payload.full_name:
        current_user.full_name = payload.full_name
        try:
            db.commit()
            db.refresh(current_user)
        except SQLAlchemyError as exc:
            db.rollback()
            logger.error(
                "Database error updating profile for user %s: %s",
                current_user.id,
                type(exc).__name__,
            )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database error while updating user profile.",
            ) from exc

    return _serialize_profile(current_user, claims, db)

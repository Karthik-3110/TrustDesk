import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.core.security import (
    FirebaseClaims,
    get_current_user,
    get_verified_firebase_claims,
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
    created_at: datetime


@router.post("/session", response_model=UserProfileResponse)
def establish_session(
    claims: FirebaseClaims = Depends(get_verified_firebase_claims),
    db: Session = Depends(get_db),
) -> User:
    """
    Verify the Firebase ID token and synchronize the user with PostgreSQL.
    Creates the user on first verified login or returns the existing record.
    """
    try:
        return sync_user_from_firebase(db, claims)
    except HTTPException:
        raise
    except Exception:
        logger.exception("Unexpected error during /api/auth/session synchronization.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error while establishing session.",
        )


@router.get("/me", response_model=UserProfileResponse)
def get_me(current_user: User = Depends(get_current_user)) -> User:
    """Return the currently authenticated and synchronized user's profile."""
    return current_user

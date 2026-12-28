import logging
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.superadmin import (
    SUPERADMIN_TOKEN_HEADER,
    attempt_limiter,
    client_key,
    create_superadmin_session,
    hash_password,
    is_superadmin_initialized,
    require_superadmin,
    revoke_session_by_raw_token,
    validate_superadmin_password,
    verify_password,
)
from app.db.database import get_db
from app.db.models import PlatformAdmin, PlatformAdminSession
from app.services.audit_service import record_audit_event

logger = logging.getLogger("trustdesk.superadmin.api")
router = APIRouter(prefix="/api/superadmin", tags=["superadmin-auth"])


class SuperAdminStatusResponse(BaseModel):
    initialized: bool
    setup_available: bool


class SuperAdminSetupRequest(BaseModel):
    setup_key: str = Field(..., min_length=1, max_length=256)
    password: str = Field(..., min_length=1, max_length=256)
    confirm_password: str = Field(..., min_length=1, max_length=256)


class SuperAdminLoginRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=256)


class SuperAdminSessionIssuedResponse(BaseModel):
    authenticated: bool
    session_token: str
    expires_at: datetime
    idle_timeout_seconds: int
    max_lifetime_seconds: int


class SuperAdminSessionCheckResponse(BaseModel):
    authenticated: bool
    expires_at: datetime
    idle_timeout_seconds: int
    max_lifetime_seconds: int


@router.get("/status", response_model=SuperAdminStatusResponse)
def superadmin_status(
    response: Response,
    db: Session = Depends(get_db),
) -> SuperAdminStatusResponse:
    """Expose only the minimum initialization state required by /superadmin."""
    response.headers["Cache-Control"] = "no-store"
    initialized = is_superadmin_initialized(db)
    return SuperAdminStatusResponse(
        initialized=initialized,
        setup_available=(not initialized) and bool(settings.superadmin_setup_key),
    )


@router.post(
    "/setup",
    response_model=SuperAdminSessionIssuedResponse,
    status_code=status.HTTP_201_CREATED,
)
def superadmin_setup(
    payload: SuperAdminSetupRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> SuperAdminSessionIssuedResponse:
    """
    One-time atomic initialization of the singleton Super Admin account.
    Issues a temporary memory-only session token (no cookies).
    """
    response.headers["Cache-Control"] = "no-store"
    key = client_key(request, "superadmin_setup")
    attempt_limiter.check_rate_limit(key, max_requests=10, window_seconds=60)

    if is_superadmin_initialized(db):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Super Admin is already initialized.",
        )

    configured_key = settings.superadmin_setup_key
    if not configured_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Super Admin initialization is disabled because SUPERADMIN_SETUP_KEY is not configured.",
        )

    if not secrets.compare_digest(payload.setup_key.strip(), configured_key):
        attempt_limiter.record_failure(key)
        record_audit_event(
            db,
            tenant_id=None,
            actor_user_id=None,
            action="superadmin.setup_failed",
            entity_type="platform_admin",
            entity_id="1",
            details={"reason": "invalid_setup_key"},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid setup key.",
        )

    if payload.password != payload.confirm_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Password and confirmation do not match.",
        )

    validate_superadmin_password(payload.password)

    now = datetime.now(timezone.utc)
    admin = PlatformAdmin(
        id=1,
        password_hash=hash_password(payload.password),
        created_at=now,
        updated_at=now,
        last_login_at=now,
    )
    try:
        db.add(admin)
        db.flush()
        session, raw_token = create_superadmin_session(
            db, request=request, response=response
        )
        record_audit_event(
            db,
            tenant_id=None,
            actor_user_id=None,
            action="superadmin.initialized",
            entity_type="platform_admin",
            entity_id="1",
            details={"actor": "superadmin"},
        )
        db.commit()
        attempt_limiter.record_success(key)
        logger.info("Independent Super Admin account initialized.")
        return SuperAdminSessionIssuedResponse(
            authenticated=True,
            session_token=raw_token,
            expires_at=session.expires_at,
            idle_timeout_seconds=settings.admin_idle_seconds,
            max_lifetime_seconds=settings.admin_session_seconds,
        )
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Super Admin is already initialized.",
        )


@router.post("/login", response_model=SuperAdminSessionIssuedResponse)
def superadmin_login(
    payload: SuperAdminLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> SuperAdminSessionIssuedResponse:
    """Authenticate using the independent Super Admin password and issue a temporary token."""
    response.headers["Cache-Control"] = "no-store"
    key = client_key(request, "superadmin_login")
    attempt_limiter.check_rate_limit(key, max_requests=10, window_seconds=60)

    admin = db.query(PlatformAdmin).filter(PlatformAdmin.id == 1).first()
    if admin is None or not verify_password(admin.password_hash, payload.password):
        attempt_limiter.record_failure(key)
        record_audit_event(
            db,
            tenant_id=None,
            actor_user_id=None,
            action="superadmin.login_failed",
            entity_type="platform_admin",
            entity_id="1",
            details={"actor": "superadmin"},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid password.",
        )

    attempt_limiter.record_success(key)
    now = datetime.now(timezone.utc)
    admin.last_login_at = now
    session, raw_token = create_superadmin_session(
        db, request=request, response=response
    )
    record_audit_event(
        db,
        tenant_id=None,
        actor_user_id=None,
        action="superadmin.login_succeeded",
        entity_type="platform_admin",
        entity_id="1",
        details={"actor": "superadmin"},
    )
    db.commit()
    return SuperAdminSessionIssuedResponse(
        authenticated=True,
        session_token=raw_token,
        expires_at=session.expires_at,
        idle_timeout_seconds=settings.admin_idle_seconds,
        max_lifetime_seconds=settings.admin_session_seconds,
    )


@router.post("/logout")
def superadmin_logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """Best-effort immediate server-side revocation for temporary Super Admin session."""
    response.headers["Cache-Control"] = "no-store"
    raw_token = request.headers.get(SUPERADMIN_TOKEN_HEADER)
    revoked = revoke_session_by_raw_token(db, raw_token)
    if revoked:
        record_audit_event(
            db,
            tenant_id=None,
            actor_user_id=None,
            action="superadmin.logout",
            entity_type="platform_admin",
            entity_id="1",
            details={"actor": "superadmin"},
        )
    db.commit()
    return {"logged_out": True, "revoked": revoked}


@router.get("/session", response_model=SuperAdminSessionCheckResponse)
def superadmin_get_session(
    response: Response,
    session: PlatformAdminSession = Depends(require_superadmin),
) -> SuperAdminSessionCheckResponse:
    """Validate the current temporary in-memory token."""
    response.headers["Cache-Control"] = "no-store"
    return SuperAdminSessionCheckResponse(
        authenticated=True,
        expires_at=session.expires_at,
        idle_timeout_seconds=settings.admin_idle_seconds,
        max_lifetime_seconds=settings.admin_session_seconds,
    )

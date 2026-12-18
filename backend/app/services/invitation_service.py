import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.tenant import OrganizationAccess
from app.db.models import Invitation, Membership, Tenant, User
from app.services.audit_service import record_audit_event

logger = logging.getLogger("trustdesk.invitations")

ALLOWED_INVITATION_ROLES = {"member", "reviewer", "admin"}


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_invitation(
    db: Session,
    *,
    access: OrganizationAccess,
    invited_email: str,
    role: str,
    expires_in_days: int = 7,
) -> tuple[Invitation, str]:
    cleaned_email = invited_email.strip().lower()
    cleaned_role = role.strip().lower()

    if cleaned_role not in ALLOWED_INVITATION_ROLES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invitation role must be member, reviewer, or admin.",
        )

    try:
        existing_member = (
            db.query(Membership.id)
            .join(User, User.id == Membership.user_id)
            .filter(
                Membership.tenant_id == access.tenant.id,
                Membership.status == "active",
                func.lower(User.email) == cleaned_email,
            )
            .first()
        )
        if existing_member is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This user is already an active member of the organization.",
            )

        now = datetime.now(timezone.utc)
        existing_pending = (
            db.query(Invitation)
            .filter(
                Invitation.tenant_id == access.tenant.id,
                func.lower(Invitation.invited_email) == cleaned_email,
                Invitation.status == "pending",
            )
            .first()
        )
        if existing_pending is not None:
            if existing_pending.expires_at > now:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="A pending invitation already exists for this email address.",
                )
            existing_pending.status = "expired"

        raw_token = secrets.token_urlsafe(32)
        token_hash = _hash_token(raw_token)

        invitation = Invitation(
            tenant_id=access.tenant.id,
            invited_email=cleaned_email,
            role=cleaned_role,
            invited_by_user_id=access.user.id,
            token_hash=token_hash,
            status="pending",
            expires_at=now + timedelta(days=expires_in_days),
        )
        db.add(invitation)
        db.flush()

        record_audit_event(
            db,
            tenant_id=access.tenant.id,
            actor_user_id=access.user.id,
            action="invitation.created",
            entity_type="invitation",
            entity_id=str(invitation.id),
            details={
                "organization_id": access.tenant.organization_id,
                "invited_email": cleaned_email,
                "role": cleaned_role,
            },
        )
        db.commit()
        db.refresh(invitation)
        return invitation, raw_token
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error creating invitation: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while creating invitation.",
        ) from exc


def list_organization_invitations(
    db: Session, *, tenant_id: str
) -> list[Invitation]:
    try:
        now = datetime.now(timezone.utc)
        invitations = (
            db.query(Invitation)
            .filter(Invitation.tenant_id == tenant_id)
            .order_by(Invitation.created_at.desc())
            .all()
        )
        changed = False
        for inv in invitations:
            if inv.status == "pending" and inv.expires_at <= now:
                inv.status = "expired"
                changed = True
        if changed:
            db.commit()
        return invitations
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error listing invitations: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while loading invitations.",
        ) from exc


def revoke_invitation(
    db: Session,
    *,
    access: OrganizationAccess,
    invitation_id: UUID,
) -> Invitation:
    try:
        inv = (
            db.query(Invitation)
            .filter(
                Invitation.id == invitation_id,
                Invitation.tenant_id == access.tenant.id,
            )
            .first()
        )
        if inv is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Invitation not found.",
            )
        if inv.status != "pending":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot revoke an invitation that is {inv.status}.",
            )

        inv.status = "revoked"
        record_audit_event(
            db,
            tenant_id=access.tenant.id,
            actor_user_id=access.user.id,
            action="invitation.revoked",
            entity_type="invitation",
            entity_id=str(inv.id),
            details={
                "organization_id": access.tenant.organization_id,
                "invited_email": inv.invited_email,
            },
        )
        db.commit()
        db.refresh(inv)
        return inv
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error revoking invitation: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while revoking invitation.",
        ) from exc


def validate_invitation_token(
    db: Session, *, raw_token: str
) -> tuple[Invitation, Tenant]:
    cleaned_token = raw_token.strip()
    if not cleaned_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invitation token is required.",
        )

    token_hash = _hash_token(cleaned_token)
    try:
        row = (
            db.query(Invitation, Tenant)
            .join(Tenant, Tenant.id == Invitation.tenant_id)
            .filter(Invitation.token_hash == token_hash)
            .first()
        )
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Invitation not found or invalid.",
            )
        inv, tenant = row
        now = datetime.now(timezone.utc)
        if inv.status == "pending" and inv.expires_at <= now:
            inv.status = "expired"
            db.commit()
            db.refresh(inv)
        return inv, tenant
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error validating invitation: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while validating invitation.",
        ) from exc


def accept_invitation(
    db: Session,
    *,
    raw_token: str,
    current_user: User,
) -> tuple[Invitation, Tenant, Membership]:
    cleaned_token = raw_token.strip()
    if not cleaned_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invitation token is required.",
        )

    token_hash = _hash_token(cleaned_token)
    try:
        row = (
            db.query(Invitation, Tenant)
            .join(Tenant, Tenant.id == Invitation.tenant_id)
            .filter(Invitation.token_hash == token_hash)
            .with_for_update()
            .first()
        )
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Invitation not found or invalid.",
            )

        inv, tenant = row
        now = datetime.now(timezone.utc)

        if inv.status == "pending" and inv.expires_at <= now:
            inv.status = "expired"
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_410_GONE,
                detail="This invitation has expired.",
            )

        if inv.status == "revoked":
            raise HTTPException(
                status_code=status.HTTP_410_GONE,
                detail="This invitation has been revoked.",
            )

        if inv.status == "accepted":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This invitation has already been accepted.",
            )

        if inv.status != "pending":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invitation cannot be accepted (status: {inv.status}).",
            )

        if current_user.email.strip().lower() != inv.invited_email.strip().lower():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This invitation was issued for a different email address.",
            )

        existing_membership = (
            db.query(Membership)
            .filter(
                Membership.tenant_id == tenant.id,
                Membership.user_id == current_user.id,
            )
            .first()
        )
        if existing_membership is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="You are already a member of this organization.",
            )

        membership = Membership(
            tenant_id=tenant.id,
            user_id=current_user.id,
            role=inv.role,
            status="active",
        )
        db.add(membership)
        db.flush()

        inv.status = "accepted"
        inv.accepted_by_user_id = current_user.id
        inv.accepted_at = now

        record_audit_event(
            db,
            tenant_id=tenant.id,
            actor_user_id=current_user.id,
            action="invitation.accepted",
            entity_type="invitation",
            entity_id=str(inv.id),
            details={
                "organization_id": tenant.organization_id,
                "role": inv.role,
            },
        )
        record_audit_event(
            db,
            tenant_id=tenant.id,
            actor_user_id=current_user.id,
            action="membership.created",
            entity_type="membership",
            entity_id=str(membership.id),
            details={"user_id": current_user.id, "role": membership.role},
        )

        db.commit()
        db.refresh(inv)
        db.refresh(membership)
        return inv, tenant, membership
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Membership already exists.",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error accepting invitation: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while accepting invitation.",
        ) from exc

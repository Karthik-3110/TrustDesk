import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, load_only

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
) -> Invitation:
    cleaned_email = invited_email.strip().lower()
    cleaned_role = role.strip().lower()

    if cleaned_role not in ALLOWED_INVITATION_ROLES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invitation role must be member, reviewer, or admin.",
        )

    try:
        # Registered users only: verify target email belongs to an active TrustDesk user
        target_user = (
            db.query(User)
            .filter(func.lower(User.email) == cleaned_email)
            .first()
        )
        if target_user is None or not target_user.is_active:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="This email is not registered in TrustDesk. The user must register first before being invited.",
            )

        existing_member = (
            db.query(Membership.id)
            .filter(
                Membership.tenant_id == access.tenant.id,
                Membership.user_id == target_user.id,
                Membership.status == "active",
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
                    detail="A pending invitation already exists for this user.",
                )
            existing_pending.status = "expired"

        internal_token_hash = _hash_token(secrets.token_urlsafe(32))

        invitation = Invitation(
            tenant_id=access.tenant.id,
            invited_email=cleaned_email,
            role=cleaned_role,
            invited_by_user_id=access.user.id,
            token_hash=internal_token_hash,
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
        return invitation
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
        logger.exception("Database error listing invitations")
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


def list_my_pending_invitations(
    db: Session, *, current_user: User
) -> list[tuple[Invitation, Tenant, User]]:
    """Return all active pending in-app invitations for the authenticated user's email."""
    user_email = current_user.email.strip().lower()
    now = datetime.now(timezone.utc)
    try:
        rows = (
            db.query(Invitation, Tenant, User)
            .options(load_only(Tenant.id, Tenant.organization_id, Tenant.name))
            .join(Tenant, Tenant.id == Invitation.tenant_id)
            .join(User, User.id == Invitation.invited_by_user_id)
            .filter(
                func.lower(Invitation.invited_email) == user_email,
                Invitation.status == "pending",
                Tenant.status == "active",
            )
            .order_by(Invitation.created_at.desc())
            .all()
        )
        active_rows: list[tuple[Invitation, Tenant, User]] = []
        expired_any = False
        for inv, tenant, inviter in rows:
            if inv.expires_at <= now:
                inv.status = "expired"
                expired_any = True
            else:
                active_rows.append((inv, tenant, inviter))
        if expired_any:
            db.commit()
        return active_rows
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error loading user invitations")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while loading your invitations.",
        ) from exc


def accept_my_invitation(
    db: Session,
    *,
    invitation_id: UUID,
    current_user: User,
) -> tuple[Invitation, Tenant, Membership]:
    try:
        row = (
            db.query(Invitation, Tenant)
            .join(Tenant, Tenant.id == Invitation.tenant_id)
            .filter(Invitation.id == invitation_id)
            .with_for_update()
            .first()
        )
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Invitation not found.",
            )

        inv, tenant = row
        if current_user.email.strip().lower() != inv.invited_email.strip().lower():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This invitation belongs to a different account.",
            )

        if tenant.status != "active":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This organization is no longer active.",
            )

        now = datetime.now(timezone.utc)
        if inv.status == "pending" and inv.expires_at <= now:
            inv.status = "expired"
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_410_GONE,
                detail="This invitation has expired.",
            )

        if inv.status in {"revoked", "rejected"}:
            raise HTTPException(
                status_code=status.HTTP_410_GONE,
                detail=f"This invitation has been {inv.status}.",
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


def reject_my_invitation(
    db: Session,
    *,
    invitation_id: UUID,
    current_user: User,
) -> Invitation:
    try:
        row = (
            db.query(Invitation, Tenant)
            .join(Tenant, Tenant.id == Invitation.tenant_id)
            .filter(Invitation.id == invitation_id)
            .with_for_update()
            .first()
        )
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Invitation not found.",
            )

        inv, tenant = row
        if current_user.email.strip().lower() != inv.invited_email.strip().lower():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This invitation belongs to a different account.",
            )

        now = datetime.now(timezone.utc)
        if inv.status == "pending" and inv.expires_at <= now:
            inv.status = "expired"
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_410_GONE,
                detail="This invitation has expired.",
            )

        if inv.status != "pending":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Invitation is already {inv.status}.",
            )

        inv.status = "rejected"
        inv.rejected_at = now

        record_audit_event(
            db,
            tenant_id=tenant.id,
            actor_user_id=current_user.id,
            action="invitation.rejected",
            entity_type="invitation",
            entity_id=str(inv.id),
            details={"organization_id": tenant.organization_id},
        )
        db.commit()
        db.refresh(inv)
        return inv
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error rejecting invitation: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while rejecting invitation.",
        ) from exc

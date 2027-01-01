import logging
from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import (
    Membership,
    OrganizationRequest,
    PlatformSettings,
    Tenant,
    User,
)
from app.services import trust
from app.services.audit_service import record_audit_event
from app.services.organization_service import _generate_unique_slug

logger = logging.getLogger("trustdesk.onboarding")


class RegistrationPaused(Exception):
    pass


def registration_available(db: Session, *, lock: bool = False) -> bool:
    # Read the column directly, bypassing any ORM identity-map snapshot.
    query = select(PlatformSettings.accept_requests).where(PlatformSettings.id == 1)
    if lock:
        # Serialize applicant changes with the admin's FOR UPDATE until commit.
        query = query.with_for_update(read=True)
    return db.scalar(query) is True


def require_registration(db: Session) -> None:
    if not registration_available(db, lock=True):
        raise RegistrationPaused()


def submit_organization_request(
    db: Session,
    *,
    current_user: User,
    organization_name: str,
    organization_type: str,
    official_email: str,
    website: str | None,
    contact_person: str | None,
    contact_email: str | None,
    contact_number: str | None,
    description: str | None,
    designation: str,
    purpose: str,
) -> OrganizationRequest:
    require_registration(db)
    cleaned_name = organization_name.strip()
    cleaned_type = organization_type.strip()
    cleaned_official_email = official_email.strip().lower()
    cleaned_website = website.strip() if website and website.strip() else None
    cleaned_contact_person = (
        contact_person.strip()
        if contact_person and contact_person.strip()
        else current_user.full_name
    )
    cleaned_contact_email = (
        contact_email.strip().lower()
        if contact_email and contact_email.strip()
        else current_user.email
    )
    cleaned_contact_number = (
        contact_number.strip()
        if contact_number and contact_number.strip()
        else None
    )
    cleaned_description = (
        description.strip() if description and description.strip() else None
    )

    try:
        existing_org = (
            db.query(Tenant.id)
            .filter(func.lower(Tenant.name) == cleaned_name.lower())
            .first()
        )
        if existing_org is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An organization with this name is already registered.",
            )

        duplicate_pending = (
            db.query(OrganizationRequest.id)
            .filter(
                OrganizationRequest.requested_by_user_id == current_user.id,
                func.lower(OrganizationRequest.organization_name)
                == cleaned_name.lower(),
                OrganizationRequest.status == "pending",
            )
            .first()
        )
        if duplicate_pending is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="You already have a pending request for this organization.",
            )

        req = OrganizationRequest(
            requested_by_user_id=current_user.id,
            organization_name=cleaned_name,
            organization_type=cleaned_type,
            official_email=cleaned_official_email,
            website=cleaned_website,
            description=cleaned_description,
            contact_person=cleaned_contact_person,
            contact_email=cleaned_contact_email,
            contact_number=cleaned_contact_number,
            designation=designation.strip(),
            purpose=purpose.strip(),
            status="pending",
        )
        db.add(req)
        db.flush()

        record_audit_event(
            db,
            tenant_id=None,
            actor_user_id=current_user.id,
            action="organization_request.submitted",
            entity_type="organization_request",
            entity_id=str(req.id),
            details={"organization_name": req.organization_name},
        )
        db.commit()
        db.refresh(req)
        return req
    except HTTPException:
        db.rollback()
        raise


def list_my_requests(db: Session, *, user_id: str) -> list[OrganizationRequest]:
    return (
        db.query(OrganizationRequest)
        .filter(OrganizationRequest.requested_by_user_id == user_id)
        .order_by(OrganizationRequest.submitted_at.desc())
        .all()
    )


def get_my_request(
    db: Session, *, request_id: UUID, user_id: str
) -> OrganizationRequest:
    req = (
        db.query(OrganizationRequest)
        .filter(OrganizationRequest.id == request_id)
        .first()
    )

    if req is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization request not found.",
        )
    if req.requested_by_user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this organization request.",
        )
    return req


def admin_list_requests(
    db: Session, *, status_filter: str | None = None
) -> list[OrganizationRequest]:
    query = db.query(OrganizationRequest).filter(
        ~OrganizationRequest.stage.in_(["draft", "ready", "email_pending", "domain_pending"])
    )
    if status_filter and status_filter in {"pending", "approved", "rejected"}:
        query = query.filter(OrganizationRequest.status == status_filter)
    return query.order_by(OrganizationRequest.submitted_at.desc()).all()


def admin_get_request(db: Session, *, request_id: UUID) -> OrganizationRequest:
    req = (
        db.query(OrganizationRequest)
        .filter(OrganizationRequest.id == request_id)
        .first()
    )

    if req is None or req.stage in {"draft", "email_pending", "domain_pending", "ready"}:
        raise HTTPException(404, "Submitted organization request not found.")
    return req


def admin_approve_request(
    db: Session,
    *,
    request_id: UUID,
    admin_user: User | None = None,
    review_notes: str | None = None,
) -> tuple[OrganizationRequest, Tenant]:
    try:
        req = (
            db.query(OrganizationRequest)
            .filter(OrganizationRequest.id == request_id)
            .with_for_update()
            .first()
        )
        if req is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Organization request not found.",
            )
        if req.status != "pending":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Request has already been {req.status}.",
            )

        tenant = trust.eligible(db, req, review_notes)
        if not tenant:
            tenant = Tenant(
                slug=_generate_unique_slug(db, req.organization_name),
                created_by_user_id=req.requested_by_user_id,
                status="active",
                public_portal_enabled=True,
                public_discoverable=True,
                allow_anonymous_reading=True,
            )
            db.add(tenant)
        app_data = req.application or {}
        tenant.name = req.organization_name
        tenant.organization_type = req.organization_type
        tenant.official_email = req.official_email
        tenant.website = req.website or app_data.get("website")
        tenant.logo_url = app_data.get("logo_url") or tenant.logo_url
        tenant.description = req.description
        tenant.industry = app_data.get("industry") or tenant.industry or req.organization_type
        tenant.verification = "verified"
        tenant.status = "active"
        db.flush()
        membership = None
        if not req.target_id:
            existing_membership = (
                db.query(Membership)
                .filter_by(tenant_id=tenant.id, user_id=req.requested_by_user_id)
                .first()
            )
            if existing_membership is None:
                membership = Membership(
                    tenant_id=tenant.id,
                    user_id=req.requested_by_user_id,
                    role="owner",
                    status="active",
                )
                db.add(membership)
                db.flush()
            else:
                existing_membership.role = "owner"
                existing_membership.status = "active"
                membership = existing_membership
        actor_id = admin_user.id if admin_user else None
        approved_at = datetime.now(UTC)
        req.status = "approved"
        req.reviewed_by_user_id = actor_id
        req.approved_tenant_id = tenant.id
        req.review_notes = review_notes.strip() if review_notes and review_notes.strip() else None
        req.reviewed_at = approved_at
        req.checks = {
            **(req.checks or {}),
            "verification_method": "SUPERADMIN_MANUAL",
            "verification_status": "VERIFIED",
            "organization_status": "ACTIVE",
            "approved_by": actor_id or "platform_admin:1",
            "approved_at": approved_at.isoformat(),
        }

        trust.event(db, req, None, "approved", "approved", review_notes or "")
        if not req.target_id:
            record_audit_event(
                db,
                tenant_id=tenant.id,
                actor_user_id=None,
                action="organization.created",
                entity_type="tenant",
                entity_id=tenant.id,
                details={
                    "verification_method": "SUPERADMIN_MANUAL",
                    "verification_status": "VERIFIED",
                },
            )
            if membership is not None:
                record_audit_event(
                    db,
                    tenant_id=tenant.id,
                    actor_user_id=None,
                    action="membership.created",
                    entity_type="membership",
                    entity_id=str(membership.id),
                    details={"role": "owner", "user_id": req.requested_by_user_id},
                )
        db.commit()
        db.refresh(req)
        db.refresh(tenant)
        return req, tenant
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        logger.warning("IntegrityError approving request: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Organization approval conflicted with an existing record.",
        ) from exc


def admin_reject_request(
    db: Session,
    *,
    request_id: UUID,
    admin_user: User | None = None,
    review_notes: str | None = None,
) -> OrganizationRequest:
    cleaned_reason = (
        review_notes.strip() if review_notes and review_notes.strip() else None
    )

    try:
        req = (
            db.query(OrganizationRequest)
            .filter(OrganizationRequest.id == request_id)
            .with_for_update()
            .first()
        )
        if req is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Organization request not found.",
            )
        if req.status != "pending":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Request has already been {req.status}.",
            )

        actor_id = admin_user.id if admin_user else None
        trust.require(
            req.stage in trust.REVIEW | {"legacy"} and cleaned_reason and len(cleaned_reason) >= 5,
            "Enter a rejection reason of at least 5 characters.",
        )
        trust.event(db, req, None, "rejected", "rejected", cleaned_reason)
        req.status = "rejected"
        req.reviewed_by_user_id = actor_id
        req.review_notes = cleaned_reason
        req.reviewed_at = datetime.now(UTC)

        record_audit_event(
            db,
            tenant_id=None,
            actor_user_id=actor_id,
            action="organization_request.rejected",
            entity_type="organization_request",
            entity_id=str(req.id),
            details={
                "organization_name": req.organization_name,
                "requested_by_user_id": req.requested_by_user_id,
                "review_notes": cleaned_reason,
                "actor": admin_user.id if admin_user else "superadmin",
            },
        )

        db.commit()
        db.refresh(req)
        return req
    except HTTPException:
        db.rollback()
        raise

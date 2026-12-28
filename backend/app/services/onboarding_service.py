import logging
from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.models import Membership, OrganizationRequest, Tenant, User, PlatformSettings
from app.services.audit_service import record_audit_event
from app.services.organization_service import _generate_unique_slug

logger = logging.getLogger("trustdesk.onboarding")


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
    if not db.get(PlatformSettings, 1).accept_requests:
        raise HTTPException(409, "New organization requests are temporarily paused.")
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
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error submitting organization request: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while submitting organization request.",
        ) from exc


def list_my_requests(db: Session, *, user_id: str) -> list[OrganizationRequest]:
    try:
        return (
            db.query(OrganizationRequest)
            .filter(OrganizationRequest.requested_by_user_id == user_id)
            .order_by(OrganizationRequest.submitted_at.desc())
            .all()
        )
    except SQLAlchemyError as exc:
        logger.error("Database error listing user requests: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while loading organization requests.",
        ) from exc


def get_my_request(
    db: Session, *, request_id: UUID, user_id: str
) -> OrganizationRequest:
    try:
        req = (
            db.query(OrganizationRequest)
            .filter(OrganizationRequest.id == request_id)
            .first()
        )
    except SQLAlchemyError as exc:
        logger.error("Database error loading request: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while loading organization request.",
        ) from exc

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
    try:
        query = db.query(OrganizationRequest)
        if status_filter and status_filter in {"pending", "approved", "rejected"}:
            query = query.filter(OrganizationRequest.status == status_filter)
        return query.order_by(OrganizationRequest.submitted_at.desc()).all()
    except SQLAlchemyError as exc:
        logger.error("Database error listing admin requests: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while loading organization requests.",
        ) from exc


def admin_get_request(db: Session, *, request_id: UUID) -> OrganizationRequest:
    try:
        req = (
            db.query(OrganizationRequest)
            .filter(OrganizationRequest.id == request_id)
            .first()
        )
    except SQLAlchemyError as exc:
        logger.error("Database error loading admin request: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while loading organization request.",
        ) from exc

    if req is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization request not found.",
        )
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

        duplicate_org = (
            db.query(Tenant.id)
            .filter(func.lower(Tenant.name) == req.organization_name.lower())
            .first()
        )
        if duplicate_org is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An organization with this name already exists.",
            )

        slug = _generate_unique_slug(db, req.organization_name)
        tenant = Tenant(
            name=req.organization_name,
            slug=slug,
            organization_type=req.organization_type,
            official_email=req.official_email,
            website=req.website,
            description=req.description,
            created_by_user_id=req.requested_by_user_id,
            status="active",
        )
        db.add(tenant)
        db.flush()

        membership = Membership(
            tenant_id=tenant.id,
            user_id=req.requested_by_user_id,
            role="owner",
            status="active",
        )
        db.add(membership)
        db.flush()

        actor_id = admin_user.id if admin_user else None
        actor_tag = admin_user.id if admin_user else "superadmin"
        req.status = "approved"
        req.reviewed_by_user_id = actor_id
        req.approved_tenant_id = tenant.id
        req.review_notes = review_notes.strip() if review_notes and review_notes.strip() else None
        req.reviewed_at = datetime.now(timezone.utc)

        record_audit_event(
            db,
            tenant_id=tenant.id,
            actor_user_id=actor_id,
            action="organization_request.approved",
            entity_type="organization_request",
            entity_id=str(req.id),
            details={
                "organization_id": tenant.organization_id,
                "tenant_id": tenant.id,
                "requested_by_user_id": req.requested_by_user_id,
                "actor": actor_tag,
            },
        )
        record_audit_event(
            db,
            tenant_id=tenant.id,
            actor_user_id=actor_id,
            action="organization.created",
            entity_type="tenant",
            entity_id=tenant.id,
            details={
                "organization_id": tenant.organization_id,
                "tenant_id": tenant.id,
                "name": tenant.name,
                "actor": actor_tag,
            },
        )
        record_audit_event(
            db,
            tenant_id=tenant.id,
            actor_user_id=actor_id,
            action="membership.created",
            entity_type="membership",
            entity_id=str(membership.id),
            details={"user_id": req.requested_by_user_id, "role": "owner", "actor": actor_tag},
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
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error approving request: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while approving organization request.",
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
        req.status = "rejected"
        req.reviewed_by_user_id = actor_id
        req.review_notes = cleaned_reason
        req.reviewed_at = datetime.now(timezone.utc)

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
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error rejecting request: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while rejecting organization request.",
        ) from exc

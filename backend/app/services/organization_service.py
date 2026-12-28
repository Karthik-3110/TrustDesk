import logging
import re
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, load_only

from app.db.models import Membership, Tenant, User
from app.services.audit_service import record_audit_event

logger = logging.getLogger("trustdesk.organizations")


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug[:120] or "organization"


def _generate_unique_slug(db: Session, name: str) -> str:
    base = slugify(name)
    candidate = base
    if db.query(Tenant.id).filter(Tenant.slug == candidate).first() is None:
        return candidate
    suffix = uuid.uuid4().hex[:6]
    return f"{base[:140]}-{suffix}"


def create_organization(
    db: Session,
    *,
    current_user: User,
    name: str,
    description: str | None,
    website: str | None,
    organization_type: str,
    official_email: str | None,
) -> tuple[Tenant, Membership, int]:
    """Create a tenant organization, assign creator as owner, and log audit events."""
    cleaned_name = name.strip()
    cleaned_type = organization_type.strip()
    cleaned_email = (official_email or current_user.email).strip().lower()
    cleaned_website = website.strip() if website and website.strip() else None
    cleaned_description = (
        description.strip() if description and description.strip() else None
    )

    try:
        duplicate = (
            db.query(Tenant.id)
            .filter(func.lower(Tenant.name) == cleaned_name.lower())
            .first()
        )
        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An organization with this name already exists.",
            )

        slug = _generate_unique_slug(db, cleaned_name)
        tenant = Tenant(
            name=cleaned_name,
            slug=slug,
            organization_type=cleaned_type,
            official_email=cleaned_email,
            website=cleaned_website,
            description=cleaned_description,
            created_by_user_id=current_user.id,
            status="active",
        )
        db.add(tenant)
        db.flush()

        membership = Membership(
            tenant_id=tenant.id,
            user_id=current_user.id,
            role="owner",
            status="active",
        )
        db.add(membership)
        db.flush()

        record_audit_event(
            db,
            tenant_id=tenant.id,
            actor_user_id=current_user.id,
            action="organization.created",
            entity_type="tenant",
            entity_id=tenant.id,
            details={
                "organization_id": tenant.organization_id,
                "tenant_id": tenant.id,
                "name": tenant.name,
                "slug": tenant.slug,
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
        db.refresh(tenant)
        db.refresh(membership)
        return tenant, membership, 1
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        logger.warning("IntegrityError creating organization: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Organization could not be created due to a conflict.",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error creating organization")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while creating organization.",
        ) from exc


def list_user_organizations(
    db: Session, *, user_id: str
) -> list[tuple[Tenant, Membership, int]]:
    """Return all active organizations where the user has an active membership."""
    try:
        rows = (
            db.query(Tenant, Membership)
            .options(load_only(Tenant.id, Tenant.organization_id, Tenant.name, Tenant.slug, Tenant.organization_type, Tenant.official_email, Tenant.description, Tenant.website, Tenant.status, Tenant.created_at))
            .join(Membership, Membership.tenant_id == Tenant.id)
            .filter(
                Membership.user_id == user_id,
                Membership.status == "active",
                Tenant.status == "active",
            )
            .order_by(Tenant.created_at.asc())
            .all()
        )
        if not rows:
            return []

        tenant_ids = [tenant.id for tenant, _ in rows]
        counts_rows = (
            db.query(Membership.tenant_id, func.count(Membership.id))
            .filter(
                Membership.tenant_id.in_(tenant_ids),
                Membership.status == "active",
            )
            .group_by(Membership.tenant_id)
            .all()
        )
        count_map = {tid: count for tid, count in counts_rows}
        return [
            (tenant, membership, count_map.get(tenant.id, 1))
            for tenant, membership in rows
        ]
    except SQLAlchemyError as exc:
        logger.exception("Database error listing organizations")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while loading organizations.",
        ) from exc


def get_organization_member_count(db: Session, *, tenant_id: str) -> int:
    try:
        count = (
            db.query(func.count(Membership.id))
            .filter(
                Membership.tenant_id == tenant_id,
                Membership.status == "active",
            )
            .scalar()
        )
        return int(count or 0)
    except SQLAlchemyError as exc:
        logger.error("Database error counting members: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while loading organization details.",
        ) from exc


def update_organization(
    db: Session,
    *,
    tenant: Tenant,
    actor_user: User,
    name: str | None,
    description: str | None,
    website: str | None,
    organization_type: str | None,
    official_email: str | None,
) -> tuple[Tenant, int]:
    """Update permitted organization fields (owner-only) and record an audit event."""
    updated_fields: dict[str, object] = {}

    try:
        if name is not None:
            cleaned_name = name.strip()
            if cleaned_name != tenant.name:
                duplicate = (
                    db.query(Tenant.id)
                    .filter(
                        func.lower(Tenant.name) == cleaned_name.lower(),
                        Tenant.id != tenant.id,
                    )
                    .first()
                )
                if duplicate is not None:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="An organization with this name already exists.",
                    )
                tenant.name = cleaned_name
                updated_fields["name"] = cleaned_name

        if description is not None:
            cleaned_desc = description.strip() or None
            if cleaned_desc != tenant.description:
                tenant.description = cleaned_desc
                updated_fields["description"] = cleaned_desc

        if website is not None:
            cleaned_web = website.strip() or None
            if cleaned_web != tenant.website:
                tenant.website = cleaned_web
                updated_fields["website"] = cleaned_web

        if organization_type is not None:
            cleaned_type = organization_type.strip()
            if cleaned_type != tenant.organization_type:
                tenant.organization_type = cleaned_type
                updated_fields["organization_type"] = cleaned_type

        if official_email is not None:
            cleaned_email = official_email.strip().lower()
            if cleaned_email != tenant.official_email:
                tenant.official_email = cleaned_email
                updated_fields["official_email"] = cleaned_email

        if updated_fields:
            record_audit_event(
                db,
                tenant_id=tenant.id,
                actor_user_id=actor_user.id,
                action="organization.updated",
                entity_type="tenant",
                entity_id=tenant.id,
                details={
                    "organization_id": tenant.organization_id,
                    "updated_fields": sorted(updated_fields.keys()),
                },
            )
            db.commit()
            db.refresh(tenant)

        member_count = get_organization_member_count(db, tenant_id=tenant.id)
        return tenant, member_count
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Organization update conflicted with an existing record.",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error updating organization: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while updating organization.",
        ) from exc


def list_organization_members(
    db: Session, *, tenant_id: str
) -> list[tuple[Membership, User]]:
    """Return all members belonging strictly to the verified tenant_id."""
    try:
        return (
            db.query(Membership, User)
            .join(User, User.id == Membership.user_id)
            .filter(Membership.tenant_id == tenant_id)
            .order_by(Membership.joined_at.asc())
            .all()
        )
    except SQLAlchemyError as exc:
        logger.error("Database error listing members: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while loading organization members.",
        ) from exc


ALLOWED_OWNER_ASSIGNABLE_ROLES = {"admin", "reviewer", "member"}


def owner_update_member_role(
    db: Session,
    *,
    tenant: Tenant,
    actor_user: User,
    target_user_id: str,
    new_role: str,
) -> tuple[Membership, User]:
    """Allow an Organization Owner to change a member's role within their organization."""
    cleaned_role = new_role.strip().lower()
    if cleaned_role not in ALLOWED_OWNER_ASSIGNABLE_ROLES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Organization owners can assign roles: admin, reviewer, or member.",
        )

    try:
        row = (
            db.query(Membership, User)
            .join(User, User.id == Membership.user_id)
            .filter(
                Membership.tenant_id == tenant.id,
                Membership.user_id == target_user_id.strip(),
            )
            .first()
        )
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Organization member not found.",
            )

        membership, target_user = row
        previous_role = membership.role
        if previous_role == cleaned_role:
            return membership, target_user

        if previous_role == "owner":
            active_owner_count = (
                db.query(func.count(Membership.id))
                .filter(
                    Membership.tenant_id == tenant.id,
                    Membership.role == "owner",
                    Membership.status == "active",
                )
                .scalar()
            )
            if int(active_owner_count or 0) <= 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Cannot downgrade the last active owner of an organization.",
                )

        membership.role = cleaned_role
        record_audit_event(
            db,
            tenant_id=tenant.id,
            actor_user_id=actor_user.id,
            action="membership.role_changed",
            entity_type="membership",
            entity_id=str(membership.id),
            details={
                "organization_id": tenant.organization_id,
                "user_id": target_user.id,
                "previous_role": previous_role,
                "new_role": cleaned_role,
                "assigned_by": "organization_owner",
            },
        )
        db.commit()
        db.refresh(membership)
        return membership, target_user
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error updating member role: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while updating member role.",
        ) from exc


def remove_organization_member(
    db: Session,
    *,
    tenant: Tenant,
    actor_user: User | None = None,
    target_user_id: str,
) -> None:
    """Remove a member from the organization while protecting the last active owner."""
    try:
        membership = (
            db.query(Membership)
            .filter(
                Membership.tenant_id == tenant.id,
                Membership.user_id == target_user_id,
            )
            .first()
        )
        if membership is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Organization member not found.",
            )

        if membership.role == "owner" and membership.status == "active":
            active_owner_count = (
                db.query(func.count(Membership.id))
                .filter(
                    Membership.tenant_id == tenant.id,
                    Membership.role == "owner",
                    Membership.status == "active",
                )
                .scalar()
            )
            if int(active_owner_count or 0) <= 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Cannot remove the last active owner of an organization.",
                )

        removed_role = membership.role
        membership_id = str(membership.id)
        db.delete(membership)
        record_audit_event(
            db,
            tenant_id=tenant.id,
            actor_user_id=actor_user.id if actor_user else None,
            action="membership.removed",
            entity_type="membership",
            entity_id=membership_id,
            details={
                "organization_id": tenant.organization_id,
                "removed_user_id": target_user_id,
                "removed_role": removed_role,
                "actor": actor_user.id if actor_user else "superadmin",
            },
        )
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error removing member: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while removing organization member.",
        ) from exc


ALLOWED_MEMBER_ROLES = {"owner", "admin", "reviewer", "member"}


def admin_list_all_organizations(
    db: Session,
) -> list[tuple[Tenant, int]]:
    """Return all approved/active organizations with member counts for Platform Admin."""
    try:
        tenants = db.query(Tenant).order_by(Tenant.created_at.desc()).all()
        if not tenants:
            return []
        tenant_ids = [t.id for t in tenants]
        counts = (
            db.query(Membership.tenant_id, func.count(Membership.id))
            .filter(
                Membership.tenant_id.in_(tenant_ids),
                Membership.status == "active",
            )
            .group_by(Membership.tenant_id)
            .all()
        )
        count_map = {tid: int(cnt) for tid, cnt in counts}
        return [(t, count_map.get(t.id, 0)) for t in tenants]
    except SQLAlchemyError as exc:
        logger.exception("Database error listing all organizations")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while loading organizations.",
        ) from exc


def admin_get_organization_by_org_id(
    db: Session, *, organization_id: str
) -> tuple[Tenant, int]:
    cleaned = organization_id.strip()
    try:
        tenant = (
            db.query(Tenant).filter(Tenant.organization_id == cleaned).first()
        )
    except SQLAlchemyError as exc:
        logger.error("Database error loading organization: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while loading organization.",
        ) from exc

    if tenant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Approved organization not found.",
        )
    count = get_organization_member_count(db, tenant_id=tenant.id)
    return tenant, count


def admin_add_organization_member(
    db: Session,
    *,
    organization_id: str,
    admin_user: User | None = None,
    target_user_id: str | None,
    target_email: str | None,
    role: str,
) -> tuple[Membership, User]:
    cleaned_role = role.strip().lower()
    if cleaned_role not in ALLOWED_MEMBER_ROLES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Role must be owner, admin, reviewer, or member.",
        )

    tenant, _ = admin_get_organization_by_org_id(db, organization_id=organization_id)
    if tenant.status != "active":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Members can only be added to active approved organizations.",
        )

    try:
        if target_user_id and target_user_id.strip():
            target_user = (
                db.query(User)
                .filter(User.id == target_user_id.strip())
                .first()
            )
        elif target_email and target_email.strip():
            target_user = (
                db.query(User)
                .filter(func.lower(User.email) == target_email.strip().lower())
                .first()
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Either user_id or email must be provided.",
            )

        if target_user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Registered user not found.",
            )
        if not target_user.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot add an inactive user to an organization.",
            )

        existing = (
            db.query(Membership.id)
            .filter(
                Membership.tenant_id == tenant.id,
                Membership.user_id == target_user.id,
            )
            .first()
        )
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="User is already a member of this organization.",
            )

        membership = Membership(
            tenant_id=tenant.id,
            user_id=target_user.id,
            role=cleaned_role,
            status="active",
        )
        db.add(membership)
        db.flush()

        record_audit_event(
            db,
            tenant_id=tenant.id,
            actor_user_id=admin_user.id if admin_user else None,
            action="membership.created",
            entity_type="membership",
            entity_id=str(membership.id),
            details={
                "organization_id": tenant.organization_id,
                "user_id": target_user.id,
                "role": cleaned_role,
                "assigned_by": "superadmin",
            },
        )
        db.commit()
        db.refresh(membership)
        return membership, target_user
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
        logger.error("Database error adding member: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while adding organization member.",
        ) from exc


def admin_update_member_role(
    db: Session,
    *,
    organization_id: str,
    admin_user: User | None = None,
    target_user_id: str,
    new_role: str,
) -> tuple[Membership, User]:
    cleaned_role = new_role.strip().lower()
    if cleaned_role not in ALLOWED_MEMBER_ROLES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Role must be owner, admin, reviewer, or member.",
        )

    tenant, _ = admin_get_organization_by_org_id(db, organization_id=organization_id)
    try:
        row = (
            db.query(Membership, User)
            .join(User, User.id == Membership.user_id)
            .filter(
                Membership.tenant_id == tenant.id,
                Membership.user_id == target_user_id.strip(),
            )
            .first()
        )
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Organization member not found.",
            )

        membership, target_user = row
        previous_role = membership.role
        if previous_role == cleaned_role:
            return membership, target_user

        if previous_role == "owner" and cleaned_role != "owner":
            active_owner_count = (
                db.query(func.count(Membership.id))
                .filter(
                    Membership.tenant_id == tenant.id,
                    Membership.role == "owner",
                    Membership.status == "active",
                )
                .scalar()
            )
            if int(active_owner_count or 0) <= 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Cannot demote the last active owner of an organization.",
                )

        membership.role = cleaned_role
        record_audit_event(
            db,
            tenant_id=tenant.id,
            actor_user_id=admin_user.id if admin_user else None,
            action="membership.role_changed",
            entity_type="membership",
            entity_id=str(membership.id),
            details={
                "organization_id": tenant.organization_id,
                "user_id": target_user.id,
                "previous_role": previous_role,
                "new_role": cleaned_role,
                "actor": admin_user.id if admin_user else "superadmin",
            },
        )
        db.commit()
        db.refresh(membership)
        return membership, target_user
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error updating member role: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while updating member role.",
        ) from exc


def admin_list_registered_users(db: Session) -> list[User]:
    try:
        return (
            db.query(User)
            .filter(User.is_active.is_(True))
            .order_by(User.id.asc())
            .all()
        )
    except SQLAlchemyError as exc:
        logger.error("Database error listing users: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while loading registered users.",
        ) from exc

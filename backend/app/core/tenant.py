import logging
from dataclasses import dataclass

from fastapi import Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.database import get_db
from app.db.models import Membership, Tenant, User

logger = logging.getLogger("trustdesk.tenant")


@dataclass(frozen=True)
class OrganizationAccess:
    tenant: Tenant
    membership: Membership | None
    user: User


def apply_transaction_tenant_context(
    db: Session, *, tenant_id: str, organization_id: str, user_id: str
) -> None:
    """Set transaction-local PostgreSQL context variables for tenant isolation."""
    db.execute(
        text(
            "SELECT set_config('app.current_tenant_id', :tid, true), "
            "set_config('app.current_organization_id', :oid, true), "
            "set_config('app.current_user_id', :uid, true)"
        ),
        {"tid": tenant_id, "oid": organization_id, "uid": user_id},
    )


def require_organization_membership(
    organization_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrganizationAccess:
    """
    Independently verify that the authenticated user holds an active membership
    in the requested organization (O001). Never trust frontend-supplied roles or IDs.
    """
    cleaned_org_id = organization_id.strip()
    if not cleaned_org_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this organization.",
        )

    try:
        row = (
            db.query(Tenant, Membership)
            .join(Membership, Membership.tenant_id == Tenant.id)
            .filter(
                Tenant.organization_id == cleaned_org_id,
                Tenant.status == "active",
                Membership.user_id == current_user.id,
                Membership.status == "active",
            )
            .first()
        )
    except SQLAlchemyError as exc:
        logger.error(
            "Database error verifying organization membership: %s",
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while verifying organization access.",
        ) from exc

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this organization.",
        )

    tenant, membership = row
    try:
        apply_transaction_tenant_context(
            db,
            tenant_id=tenant.id,
            organization_id=tenant.organization_id,
            user_id=current_user.id,
        )
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(503, "Could not verify workspace access.") from exc

    return OrganizationAccess(
        tenant=tenant,
        membership=membership,
        user=current_user,
    )


def require_organization_owner(
    access: OrganizationAccess = Depends(require_organization_membership),
) -> OrganizationAccess:
    """Restrict access to organization owners."""
    if access.membership.role != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only organization owners can perform this action.",
        )
    return access


def require_organization_publisher(
    access: OrganizationAccess = Depends(require_organization_membership),
) -> OrganizationAccess:
    """Restrict publishing/profile/category management to owners and admins."""
    if access.membership.role not in {"owner", "admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only organization owners or admins can perform this action.",
        )
    return access

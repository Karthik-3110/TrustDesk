from dataclasses import dataclass

from fastapi import Request, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.database import get_db
from app.db.models import Membership, Tenant, User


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
    request: Request,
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

    row = (
        db.query(Tenant, Membership)
        .join(Membership, Membership.tenant_id == Tenant.id)
        .filter(
            Tenant.organization_id == cleaned_org_id,
            Tenant.status == "active",
            Membership.user_id == current_user.id,
            Membership.status == "active",
        )
        .with_for_update(read=request.method == "GET", of=(Tenant, Membership))
        .first()
    )

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this organization.",
        )

    tenant, membership = row
    apply_transaction_tenant_context(
        db,
        tenant_id=tenant.id,
        organization_id=tenant.organization_id,
        user_id=current_user.id,
    )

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


BASE = {"organization.read", "members.read", "documents.read"}
REQUESTS = {
    "requests." + action
    for action in ("read", "create", "update", "publish", "close", "archive", "invite")
}
REVIEWS = {
    "submissions." + action
    for action in ("read", "review", "approve", "reject", "request_corrections")
} | {"submission_documents.preview", "submission_documents.download"}
MANAGE = (
    BASE
    | REQUESTS
    | REVIEWS
    | {
        "submissions.assign",
        "submissions.security",
        "organization.update",
        "members.invite",
        "members.remove",
        "roles.assign",
        "documents.upload",
        "documents.update",
        "documents.delete",
        "documents.review",
        "documents.publish",
        "sentinel.read",
        "audit.read",
    }
)
PERMISSIONS = {
    "owner": MANAGE | {"ownership.transfer", "admins.manage"},
    "admin": MANAGE,
    "publisher": BASE | {"documents.publish", "sentinel.read"},
    "document_manager": REQUESTS
    | BASE
    | {"documents.upload", "documents.update", "sentinel.read"},
    "reviewer": REVIEWS | BASE | {"documents.review", "sentinel.read"},
    "member": BASE | {"documents.upload"},
}
ASSIGNABLE = set(PERMISSIONS) - {"owner"}


def permitted(permission):
    def authorize(
        access: OrganizationAccess = Depends(require_organization_membership),
    ):
        if permission not in PERMISSIONS.get(access.membership.role, set()):
            raise HTTPException(403, "Missing permission: " + permission)
        return access

    return authorize


require_organization_publisher = permitted("documents.publish")

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.onboarding import OrganizationRequestResponse, serialize_org_request
from app.api.organizations import OrganizationMemberResponse
from app.core.security import require_platform_admin
from app.db.database import get_db
from app.db.models import User
from app.services import onboarding_service, organization_service

router = APIRouter(prefix="/api/admin", tags=["admin"])


class ApproveRequestBody(BaseModel):
    review_notes: str | None = Field(default=None, max_length=1000)


class RejectRequestBody(BaseModel):
    review_notes: str | None = Field(default=None, max_length=1000)


class AdminOrganizationSummary(BaseModel):
    organization_id: str
    tenant_id: str
    name: str
    slug: str
    organization_type: str
    official_email: str
    website: str | None
    description: str | None
    status: str
    member_count: int
    created_at: datetime


class AdminUserSummary(BaseModel):
    id: str
    full_name: str
    email: str
    is_active: bool


class AdminAddMemberRequest(BaseModel):
    user_id: str | None = None
    email: str | None = None
    role: str = Field(default="member")


class AdminUpdateMemberRoleRequest(BaseModel):
    role: str


@router.get(
    "/organization-requests",
    response_model=list[OrganizationRequestResponse],
)
def admin_list_requests_endpoint(
    status: str | None = Query(default=None),
    _: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> list[OrganizationRequestResponse]:
    rows = onboarding_service.admin_list_requests(db, status_filter=status)
    return [serialize_org_request(req, db) for req in rows]


@router.get(
    "/organization-requests/{request_id}",
    response_model=OrganizationRequestResponse,
)
def admin_get_request_endpoint(
    request_id: UUID,
    _: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> OrganizationRequestResponse:
    req = onboarding_service.admin_get_request(db, request_id=request_id)
    return serialize_org_request(req, db)


@router.post(
    "/organization-requests/{request_id}/approve",
    response_model=OrganizationRequestResponse,
)
def admin_approve_request_endpoint(
    request_id: UUID,
    payload: ApproveRequestBody | None = None,
    admin_user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> OrganizationRequestResponse:
    req, _ = onboarding_service.admin_approve_request(
        db,
        request_id=request_id,
        admin_user=admin_user,
        review_notes=payload.review_notes if payload else None,
    )
    return serialize_org_request(req, db)


@router.post(
    "/organization-requests/{request_id}/reject",
    response_model=OrganizationRequestResponse,
)
def admin_reject_request_endpoint(
    request_id: UUID,
    payload: RejectRequestBody | None = None,
    admin_user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> OrganizationRequestResponse:
    req = onboarding_service.admin_reject_request(
        db,
        request_id=request_id,
        admin_user=admin_user,
        review_notes=payload.review_notes if payload else None,
    )
    return serialize_org_request(req, db)


@router.get("/users", response_model=list[AdminUserSummary])
def admin_list_users_endpoint(
    _: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> list[AdminUserSummary]:
    users = organization_service.admin_list_registered_users(db)
    return [
        AdminUserSummary(
            id=u.id,
            full_name=u.full_name,
            email=u.email,
            is_active=u.is_active,
        )
        for u in users
    ]


@router.get("/organizations", response_model=list[AdminOrganizationSummary])
def admin_list_organizations_endpoint(
    _: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> list[AdminOrganizationSummary]:
    rows = organization_service.admin_list_all_organizations(db)
    return [
        AdminOrganizationSummary(
            organization_id=t.organization_id,
            tenant_id=t.id,
            name=t.name,
            slug=t.slug,
            organization_type=t.organization_type,
            official_email=t.official_email,
            website=t.website,
            description=t.description,
            status=t.status,
            member_count=count,
            created_at=t.created_at,
        )
        for t, count in rows
    ]


@router.get(
    "/organizations/{organization_id}",
    response_model=AdminOrganizationSummary,
)
def admin_get_organization_endpoint(
    organization_id: str,
    _: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> AdminOrganizationSummary:
    t, count = organization_service.admin_get_organization_by_org_id(
        db, organization_id=organization_id
    )
    return AdminOrganizationSummary(
        organization_id=t.organization_id,
        tenant_id=t.id,
        name=t.name,
        slug=t.slug,
        organization_type=t.organization_type,
        official_email=t.official_email,
        website=t.website,
        description=t.description,
        status=t.status,
        member_count=count,
        created_at=t.created_at,
    )


@router.get(
    "/organizations/{organization_id}/members",
    response_model=list[OrganizationMemberResponse],
)
def admin_list_organization_members_endpoint(
    organization_id: str,
    _: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> list[OrganizationMemberResponse]:
    t, _ = organization_service.admin_get_organization_by_org_id(
        db, organization_id=organization_id
    )
    rows = organization_service.list_organization_members(db, tenant_id=t.id)
    return [
        OrganizationMemberResponse(
            user_id=u.id,
            full_name=u.full_name,
            email=u.email,
            role=m.role,
            status=m.status,
            joined_at=m.joined_at,
        )
        for m, u in rows
    ]


@router.post(
    "/organizations/{organization_id}/members",
    response_model=OrganizationMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
def admin_add_organization_member_endpoint(
    organization_id: str,
    payload: AdminAddMemberRequest,
    admin_user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> OrganizationMemberResponse:
    membership, user = organization_service.admin_add_organization_member(
        db,
        organization_id=organization_id,
        admin_user=admin_user,
        target_user_id=payload.user_id,
        target_email=payload.email,
        role=payload.role,
    )
    return OrganizationMemberResponse(
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=membership.role,
        status=membership.status,
        joined_at=membership.joined_at,
    )


@router.patch(
    "/organizations/{organization_id}/members/{user_id}",
    response_model=OrganizationMemberResponse,
)
def admin_update_member_role_endpoint(
    organization_id: str,
    user_id: str,
    payload: AdminUpdateMemberRoleRequest,
    admin_user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> OrganizationMemberResponse:
    membership, user = organization_service.admin_update_member_role(
        db,
        organization_id=organization_id,
        admin_user=admin_user,
        target_user_id=user_id,
        new_role=payload.role,
    )
    return OrganizationMemberResponse(
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=membership.role,
        status=membership.status,
        joined_at=membership.joined_at,
    )


@router.delete(
    "/organizations/{organization_id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def admin_remove_member_endpoint(
    organization_id: str,
    user_id: str,
    admin_user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> None:
    t, _ = organization_service.admin_get_organization_by_org_id(
        db, organization_id=organization_id
    )
    organization_service.remove_organization_member(
        db,
        tenant=t,
        actor_user=admin_user,
        target_user_id=user_id,
    )

from datetime import datetime

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.core.superadmin import require_superadmin
from app.core.tenant import (
    PERMISSIONS,
    permitted,
    OrganizationAccess,
    require_organization_membership,
    require_organization_owner,
)
from app.db.database import get_db
from app.db.models import Membership, Tenant, User
from app.services import organization_service

router = APIRouter(prefix="/api/organizations", tags=["organizations"])


def _validate_non_empty(value: str, field_label: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_label} cannot be empty.")
    return cleaned


def _validate_optional_url(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if not (cleaned.startswith("http://") or cleaned.startswith("https://")):
        raise ValueError("Website must start with http:// or https://.")
    return cleaned


class OrganizationCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=1000)
    website: str | None = Field(default=None, max_length=255)
    organization_type: str = Field(default="Enterprise", min_length=2, max_length=50)
    official_email: str | None = Field(default=None, max_length=320)

    @field_validator("name")
    @classmethod
    def check_name(cls, v: str) -> str:
        return _validate_non_empty(v, "Organization name")

    @field_validator("organization_type")
    @classmethod
    def check_type(cls, v: str) -> str:
        return _validate_non_empty(v, "Organization type")

    @field_validator("website")
    @classmethod
    def check_website(cls, v: str | None) -> str | None:
        return _validate_optional_url(v)


class OrganizationUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=1000)
    website: str | None = Field(default=None, max_length=255)
    organization_type: str | None = Field(default=None, min_length=2, max_length=50)
    official_email: str | None = Field(default=None, max_length=320)

    @field_validator("name")
    @classmethod
    def check_name(cls, v: str | None) -> str | None:
        return _validate_non_empty(v, "Organization name") if v is not None else None

    @field_validator("organization_type")
    @classmethod
    def check_type(cls, v: str | None) -> str | None:
        return _validate_non_empty(v, "Organization type") if v is not None else None

    @field_validator("website")
    @classmethod
    def check_website(cls, v: str | None) -> str | None:
        return _validate_optional_url(v)


class OrganizationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    organization_id: str
    tenant_id: str
    name: str
    slug: str
    organization_type: str
    official_email: str
    website: str | None
    description: str | None
    status: str
    role: str
    member_count: int
    verification: str
    permissions: list[str]
    created_at: datetime


class OwnerUpdateMemberRoleRequest(BaseModel):
    role: str


class OrganizationMemberResponse(BaseModel):
    user_id: str
    full_name: str
    email: str
    role: str
    status: str
    joined_at: datetime


def _to_org_response(
    tenant: Tenant, membership: Membership, member_count: int
) -> OrganizationResponse:
    return OrganizationResponse(
        organization_id=tenant.organization_id,
        tenant_id=tenant.id,
        name=tenant.name,
        slug=tenant.slug,
        organization_type=tenant.organization_type,
        official_email=tenant.official_email,
        website=tenant.website,
        description=tenant.description,
        status=tenant.status,
        role=membership.role,
        verification=tenant.verification,
        permissions=sorted(PERMISSIONS[membership.role]),
        member_count=member_count,
        created_at=tenant.created_at,
    )


@router.post(
    "",
    response_model=OrganizationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_organization_endpoint(
    payload: OrganizationCreateRequest,
    _session=Depends(require_superadmin),
    db: Session = Depends(get_db),
) -> OrganizationResponse:
    owner_email = (payload.official_email or "").strip().lower()
    owner_user = (
        db.query(User).filter(User.email == owner_email).first()
        if owner_email
        else None
    )
    if owner_user is None:
        from fastapi import HTTPException

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Official email must match an existing registered user to assign as initial owner.",
        )
    tenant, membership, member_count = organization_service.create_organization(
        db,
        current_user=owner_user,
        name=payload.name,
        description=payload.description,
        website=payload.website,
        organization_type=payload.organization_type,
        official_email=payload.official_email,
    )
    return _to_org_response(tenant, membership, member_count)


@router.get("", response_model=list[OrganizationResponse])
def list_organizations_endpoint(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OrganizationResponse]:
    rows = organization_service.list_user_organizations(db, user_id=current_user.id)
    return [_to_org_response(t, m, count) for t, m, count in rows]


@router.get("/{organization_id}", response_model=OrganizationResponse)
def get_organization_endpoint(
    access: OrganizationAccess = Depends(require_organization_membership),
    db: Session = Depends(get_db),
) -> OrganizationResponse:
    member_count = organization_service.get_organization_member_count(
        db, tenant_id=access.tenant.id
    )
    return _to_org_response(access.tenant, access.membership, member_count)


@router.patch("/{organization_id}", response_model=OrganizationResponse)
def update_organization_endpoint(
    payload: OrganizationUpdateRequest,
    access: OrganizationAccess = Depends(require_organization_owner),
    db: Session = Depends(get_db),
) -> OrganizationResponse:
    tenant, member_count = organization_service.update_organization(
        db,
        tenant=access.tenant,
        actor_user=access.user,
        name=payload.name,
        description=payload.description,
        website=payload.website,
        organization_type=payload.organization_type,
        official_email=payload.official_email,
    )
    return _to_org_response(tenant, access.membership, member_count)


@router.get(
    "/{organization_id}/members",
    response_model=list[OrganizationMemberResponse],
)
def list_organization_members_endpoint(
    access: OrganizationAccess = Depends(require_organization_membership),
    db: Session = Depends(get_db),
) -> list[OrganizationMemberResponse]:
    rows = organization_service.list_organization_members(
        db, tenant_id=access.tenant.id
    )
    return [
        OrganizationMemberResponse(
            user_id=user.id,
            full_name=user.full_name,
            email=user.email,
            role=membership.role,
            status=membership.status,
            joined_at=membership.joined_at,
        )
        for membership, user in rows
    ]


@router.patch(
    "/{organization_id}/members/{user_id}/role",
    response_model=OrganizationMemberResponse,
)
def owner_update_member_role_endpoint(
    user_id: str,
    payload: OwnerUpdateMemberRoleRequest,
    access: OrganizationAccess = Depends(permitted("roles.assign")),
    db: Session = Depends(get_db),
) -> OrganizationMemberResponse:
    membership, user = organization_service.owner_update_member_role(
        db,
        tenant=access.tenant,
        actor_user=access.user,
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
    "/{organization_id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def owner_remove_member_endpoint(
    user_id: str,
    access: OrganizationAccess = Depends(permitted("members.remove")),
    db: Session = Depends(get_db),
) -> None:
    organization_service.remove_organization_member(
        db,
        tenant=access.tenant,
        actor_user=access.user,
        target_user_id=user_id,
    )

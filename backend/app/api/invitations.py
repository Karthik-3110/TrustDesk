from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.core.tenant import OrganizationAccess, require_organization_owner
from app.db.database import get_db
from app.db.models import User
from app.services import invitation_service

router = APIRouter(tags=["invitations"])


class InvitationCreateRequest(BaseModel):
    invited_email: str = Field(..., min_length=3, max_length=320)
    role: str = Field(default="member")

    @field_validator("invited_email")
    @classmethod
    def check_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if "@" not in cleaned:
            raise ValueError("Please enter a valid email address.")
        return cleaned


class InvitationResponse(BaseModel):
    id: UUID
    organization_id: str
    tenant_id: str
    invited_email: str
    role: str
    status: str
    expires_at: datetime
    created_at: datetime
    accepted_at: datetime | None


class InvitationCreateResponse(InvitationResponse):
    invitation_token: str


class InvitationPreviewResponse(BaseModel):
    organization_id: str
    organization_name: str
    invited_email: str
    role: str
    status: str
    expires_at: datetime


class InvitationAcceptResponse(BaseModel):
    organization_id: str
    tenant_id: str
    organization_name: str
    role: str
    status: str


@router.post(
    "/api/organizations/{organization_id}/invitations",
    response_model=InvitationCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_invitation_endpoint(
    payload: InvitationCreateRequest,
    access: OrganizationAccess = Depends(require_organization_owner),
    db: Session = Depends(get_db),
) -> InvitationCreateResponse:
    inv, raw_token = invitation_service.create_invitation(
        db,
        access=access,
        invited_email=payload.invited_email,
        role=payload.role,
    )
    return InvitationCreateResponse(
        id=inv.id,
        organization_id=access.tenant.organization_id,
        tenant_id=access.tenant.id,
        invited_email=inv.invited_email,
        role=inv.role,
        status=inv.status,
        expires_at=inv.expires_at,
        created_at=inv.created_at,
        accepted_at=inv.accepted_at,
        invitation_token=raw_token,
    )


@router.get(
    "/api/organizations/{organization_id}/invitations",
    response_model=list[InvitationResponse],
)
def list_invitations_endpoint(
    access: OrganizationAccess = Depends(require_organization_owner),
    db: Session = Depends(get_db),
) -> list[InvitationResponse]:
    rows = invitation_service.list_organization_invitations(
        db, tenant_id=access.tenant.id
    )
    return [
        InvitationResponse(
            id=inv.id,
            organization_id=access.tenant.organization_id,
            tenant_id=access.tenant.id,
            invited_email=inv.invited_email,
            role=inv.role,
            status=inv.status,
            expires_at=inv.expires_at,
            created_at=inv.created_at,
            accepted_at=inv.accepted_at,
        )
        for inv in rows
    ]


@router.post(
    "/api/organizations/{organization_id}/invitations/{invitation_id}/revoke",
    response_model=InvitationResponse,
)
def revoke_invitation_endpoint(
    invitation_id: UUID,
    access: OrganizationAccess = Depends(require_organization_owner),
    db: Session = Depends(get_db),
) -> InvitationResponse:
    inv = invitation_service.revoke_invitation(
        db, access=access, invitation_id=invitation_id
    )
    return InvitationResponse(
        id=inv.id,
        organization_id=access.tenant.organization_id,
        tenant_id=access.tenant.id,
        invited_email=inv.invited_email,
        role=inv.role,
        status=inv.status,
        expires_at=inv.expires_at,
        created_at=inv.created_at,
        accepted_at=inv.accepted_at,
    )


@router.get(
    "/api/invitations/{token}",
    response_model=InvitationPreviewResponse,
)
def validate_invitation_endpoint(
    token: str,
    db: Session = Depends(get_db),
) -> InvitationPreviewResponse:
    inv, tenant = invitation_service.validate_invitation_token(db, raw_token=token)
    return InvitationPreviewResponse(
        organization_id=tenant.organization_id,
        organization_name=tenant.name,
        invited_email=inv.invited_email,
        role=inv.role,
        status=inv.status,
        expires_at=inv.expires_at,
    )


@router.post(
    "/api/invitations/{token}/accept",
    response_model=InvitationAcceptResponse,
)
def accept_invitation_endpoint(
    token: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InvitationAcceptResponse:
    _, tenant, membership = invitation_service.accept_invitation(
        db, raw_token=token, current_user=current_user
    )
    return InvitationAcceptResponse(
        organization_id=tenant.organization_id,
        tenant_id=tenant.id,
        organization_name=tenant.name,
        role=membership.role,
        status=membership.status,
    )

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.core.tenant import OrganizationAccess, permitted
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
    rejected_at: datetime | None = None


class MyInvitationResponse(BaseModel):
    id: UUID
    organization_id: str
    tenant_id: str
    organization_name: str
    invited_email: str
    role: str
    invited_by_name: str
    invited_by_email: str
    status: str
    created_at: datetime
    expires_at: datetime


class InvitationAcceptResponse(BaseModel):
    organization_id: str
    tenant_id: str
    organization_name: str
    role: str
    status: str


@router.post(
    "/api/organizations/{organization_id}/invitations",
    response_model=InvitationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_invitation_endpoint(
    payload: InvitationCreateRequest,
    access: OrganizationAccess = Depends(permitted("members.invite")),
    db: Session = Depends(get_db),
) -> InvitationResponse:
    inv = invitation_service.create_invitation(
        db,
        access=access,
        invited_email=payload.invited_email,
        role=payload.role,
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
        rejected_at=inv.rejected_at,
    )


@router.get(
    "/api/organizations/{organization_id}/invitations",
    response_model=list[InvitationResponse],
)
def list_invitations_endpoint(
    access: OrganizationAccess = Depends(permitted("members.invite")),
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
            rejected_at=inv.rejected_at,
        )
        for inv in rows
    ]


@router.delete(
    "/api/organizations/{organization_id}/invitations/{invitation_id}",
    response_model=InvitationResponse,
)
def revoke_invitation_endpoint(
    invitation_id: UUID,
    access: OrganizationAccess = Depends(permitted("members.invite")),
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
        rejected_at=inv.rejected_at,
    )


@router.get(
    "/api/me/invitations",
    response_model=list[MyInvitationResponse],
)
def list_my_invitations_endpoint(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MyInvitationResponse]:
    rows = invitation_service.list_my_pending_invitations(
        db, current_user=current_user
    )
    return [
        MyInvitationResponse(
            id=inv.id,
            organization_id=tenant.organization_id,
            tenant_id=tenant.id,
            organization_name=tenant.name,
            invited_email=inv.invited_email,
            role=inv.role,
            invited_by_name=inviter.full_name if inviter else "TrustDesk",
            invited_by_email=inviter.email if inviter else "",
            status=inv.status,
            created_at=inv.created_at,
            expires_at=inv.expires_at,
        )
        for inv, tenant, inviter in rows
    ]


@router.post(
    "/api/me/invitations/{invitation_id}/accept",
    response_model=InvitationAcceptResponse,
)
def accept_my_invitation_endpoint(
    invitation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InvitationAcceptResponse:
    _, tenant, membership = invitation_service.accept_my_invitation(
        db, invitation_id=invitation_id, current_user=current_user
    )
    return InvitationAcceptResponse(
        organization_id=tenant.organization_id,
        tenant_id=tenant.id,
        organization_name=tenant.name,
        role=membership.role,
        status=membership.status,
    )


@router.post(
    "/api/me/invitations/{invitation_id}/reject",
    response_model=InvitationResponse,
)
def reject_my_invitation_endpoint(
    invitation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InvitationResponse:
    inv = invitation_service.reject_my_invitation(
        db, invitation_id=invitation_id, current_user=current_user
    )
    return InvitationResponse(
        id=inv.id,
        organization_id="",
        tenant_id=inv.tenant_id,
        invited_email=inv.invited_email,
        role=inv.role,
        status=inv.status,
        expires_at=inv.expires_at,
        created_at=inv.created_at,
        accepted_at=inv.accepted_at,
        rejected_at=inv.rejected_at,
    )

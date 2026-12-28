from datetime import datetime
from typing import Literal
from sqlalchemy import func
from app.services.audit_service import record_audit_event
from app.core.config import settings
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.onboarding import OrganizationRequestResponse, serialize_org_request, serialize_requests
from app.api.organizations import OrganizationMemberResponse
from app.core.superadmin import require_superadmin
from app.db.database import get_db
from app.db.models import User, AuditLog, Document, Tenant, PlatformSettings, OrganizationRequest
from app.services import onboarding_service, organization_service

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_superadmin)])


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
    verification: str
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
    db: Session = Depends(get_db),
) -> list[OrganizationRequestResponse]:
    rows = onboarding_service.admin_list_requests(db, status_filter=status)
    return serialize_requests(rows, db, admin=True)


@router.get(
    "/organization-requests/{request_id}",
    response_model=OrganizationRequestResponse,
)
def admin_get_request_endpoint(
    request_id: UUID,
    db: Session = Depends(get_db),
) -> OrganizationRequestResponse:
    req = onboarding_service.admin_get_request(db, request_id=request_id)
    return serialize_org_request(req, db, admin=True)


@router.post(
    "/organization-requests/{request_id}/approve",
    response_model=OrganizationRequestResponse,
)
def admin_approve_request_endpoint(
    request_id: UUID,
    payload: ApproveRequestBody | None = None,
    db: Session = Depends(get_db),
) -> OrganizationRequestResponse:
    req, _ = onboarding_service.admin_approve_request(
        db,
        request_id=request_id,
        admin_user=None,
        review_notes=payload.review_notes if payload else None,
    )
    return serialize_org_request(req, db, admin=True)


@router.post(
    "/organization-requests/{request_id}/reject",
    response_model=OrganizationRequestResponse,
)
def admin_reject_request_endpoint(
    request_id: UUID,
    payload: RejectRequestBody | None = None,
    db: Session = Depends(get_db),
) -> OrganizationRequestResponse:
    req = onboarding_service.admin_reject_request(
        db,
        request_id=request_id,
        admin_user=None,
        review_notes=payload.review_notes if payload else None,
    )
    return serialize_org_request(req, db, admin=True)


@router.get("/users", response_model=list[AdminUserSummary])
def admin_list_users_endpoint(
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
            verification=t.verification,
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
    db: Session = Depends(get_db),
) -> AdminOrganizationSummary:
    t, count = organization_service.admin_get_organization_by_org_id(db, organization_id=organization_id)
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
        verification=t.verification,
        member_count=count,
        created_at=t.created_at,
    )


@router.get(
    "/organizations/{organization_id}/members",
    response_model=list[OrganizationMemberResponse],
)
def admin_list_organization_members_endpoint(
    organization_id: str,
    db: Session = Depends(get_db),
) -> list[OrganizationMemberResponse]:
    t, _ = organization_service.admin_get_organization_by_org_id(db, organization_id=organization_id)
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
    db: Session = Depends(get_db),
) -> OrganizationMemberResponse:
    membership, user = organization_service.admin_add_organization_member(
        db,
        organization_id=organization_id,
        admin_user=None,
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
        joined_at=membership.created_at,
    )


@router.patch(
    "/organizations/{organization_id}/members/{user_id}",
    response_model=OrganizationMemberResponse,
)
def admin_update_member_role_endpoint(
    organization_id: str,
    user_id: str,
    payload: AdminUpdateMemberRoleRequest,
    db: Session = Depends(get_db),
) -> OrganizationMemberResponse:
    membership, user = organization_service.admin_update_member_role(
        db,
        organization_id=organization_id,
        admin_user=None,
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
    db: Session = Depends(get_db),
) -> None:
    t, _ = organization_service.admin_get_organization_by_org_id(db, organization_id=organization_id)
    organization_service.remove_organization_member(
        db,
        tenant=t,
        actor_user=None,
        target_user_id=user_id,
    )


@router.get("/overview")
def overview(db: Session = Depends(get_db)):
    return {
        "accept_requests": db.get(PlatformSettings, 1).accept_requests,
        "organizations": db.query(Tenant).count(),
        "pending": db.query(OrganizationRequest)
        .filter(
            OrganizationRequest.stage.in_(
                ["legal_review_pending", "authorization_review_pending", "under_review", "legacy"]
            ),
            OrganizationRequest.status == "pending",
        )
        .count(),
        "users": db.query(User).count(),
        "screening": dict(
            db.query(Document.scan_status, func.count(Document.id)).group_by(Document.scan_status).all()
        ),
        "limits": {
            "upload_mb": settings.max_upload_bytes / 1048576,
            "files": settings.max_upload_files,
            "session_seconds": settings.admin_session_seconds,
            "idle_seconds": settings.admin_idle_seconds,
        },
    }


@router.get("/activity")
def activity(page: int = Query(1, ge=1), security: bool = False, db: Session = Depends(get_db)):
    query = db.query(
        AuditLog.created_at,
        AuditLog.actor_user_id,
        AuditLog.tenant_id,
        AuditLog.action,
        AuditLog.entity_id,
    )
    if security:
        query = query.filter(
            AuditLog.action.in_(
                [
                    "document.scanned",
                    "organization.suspended",
                    "organization.revoked",
                    "ownership.transferred",
                    "application.email_failed",
                    "application.domain_failed",
                    "report.impersonation",
                    "membership.removed",
                    "membership.role_changed",
                    "superadmin.initialized",
                    "superadmin.login_succeeded",
                    "superadmin.login_failed",
                    "superadmin.logout",
                    "superadmin.setup_failed",
                    "superadmin.password_reset",
                    "platform.settings_changed",
                ]
            )
        )
    rows = (
        query.order_by(AuditLog.created_at.desc(), AuditLog.id).offset((page - 1) * 25).limit(26).all()
    )
    return [dict(row._mapping) for row in rows]


@router.patch("/organizations/{organization_id}/status")
def change_status(
    organization_id: str,
    state: Literal["active", "suspended", "revoked"],
    db: Session = Depends(get_db),
):
    tenant, _ = organization_service.admin_get_organization_by_org_id(
        db, organization_id=organization_id
    )
    if state == "revoked":
        tenant.verification = "revoked"
    tenant.status = state
    record_audit_event(
        db,
        tenant_id=tenant.id,
        actor_user_id=None,
        action="organization." + state,
        entity_type="organization",
        entity_id=organization_id,
        details={"actor": "superadmin"},
    )
    db.commit()
    return {"status": state}


@router.post("/organizations/{organization_id}/verify")
def manually_verify_organization(
    organization_id: str,
    db: Session = Depends(get_db),
):
    tenant, _ = organization_service.admin_get_organization_by_org_id(
        db, organization_id=organization_id
    )
    if tenant.status == "revoked":
        from fastapi import HTTPException
        raise HTTPException(409, "Revoked organizations cannot be verified.")
    tenant.verification = "verified"
    tenant.status = "active"
    record_audit_event(
        db,
        tenant_id=tenant.id,
        actor_user_id=None,
        action="organization.manually_verified",
        entity_type="organization",
        entity_id=organization_id,
        details={
            "actor": "superadmin",
            "verification_method": "SUPERADMIN_MANUAL",
            "verification_status": "VERIFIED",
        },
    )
    db.commit()
    return {
        "organization_id": tenant.organization_id,
        "status": tenant.status,
        "verification": tenant.verification,
    }


@router.patch("/settings")
def update_settings(
    accept_requests: bool,
    db: Session = Depends(get_db),
):
    config = db.get(PlatformSettings, 1, with_for_update=True)
    config.accept_requests = accept_requests
    record_audit_event(
        db,
        tenant_id=None,
        actor_user_id=None,
        action="platform.settings_changed",
        entity_type="platform",
        entity_id="1",
        details={"accept_requests": accept_requests, "actor": "superadmin"},
    )
    db.commit()
    return {"accept_requests": accept_requests}

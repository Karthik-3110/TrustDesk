from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from app.core.security import Actor
from app.db.database import DB
from app.db.models import Evidence, OrganizationRequest, Tenant
from app.services import onboarding_service, organization_service, trust

router = APIRouter(prefix="/api/organization-requests", tags=["onboarding"])


def _clean_required(v: str, label: str) -> str:
    cleaned = v.strip()
    if not cleaned:
        raise ValueError(f"{label} cannot be empty.")
    return cleaned


class OrganizationRequestCreate(BaseModel):
    organization_name: str = Field(..., min_length=2, max_length=150)
    organization_type: str = Field(..., min_length=2, max_length=50)
    official_email: str = Field(..., min_length=3, max_length=320)
    website: str | None = Field(default=None, max_length=255)
    contact_person: str | None = Field(default=None, max_length=150)
    contact_email: str | None = Field(default=None, max_length=320)
    contact_number: str | None = Field(default=None, max_length=40)
    description: str | None = Field(default=None, max_length=1500)
    designation: str = Field(..., min_length=2, max_length=100)
    purpose: str = Field(..., min_length=5, max_length=2000)

    @field_validator("organization_name")
    @classmethod
    def check_org_name(cls, v: str) -> str:
        return _clean_required(v, "Organization name")

    @field_validator("organization_type")
    @classmethod
    def check_org_type(cls, v: str) -> str:
        return _clean_required(v, "Organization type")

    @field_validator("official_email")
    @classmethod
    def check_official_email(cls, v: str) -> str:
        cleaned = _clean_required(v, "Official email")
        if "@" not in cleaned:
            raise ValueError("Official email must be a valid email address.")
        return cleaned

    @field_validator("website")
    @classmethod
    def check_website(cls, v: str | None) -> str | None:
        return organization_service.validate_optional_url(v)

    @field_validator("designation")
    @classmethod
    def check_designation(cls, v: str) -> str:
        return _clean_required(v, "Designation")

    @field_validator("purpose")
    @classmethod
    def check_purpose(cls, v: str) -> str:
        return _clean_required(v, "Reason for using TrustDesk")


class OrganizationRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    requested_by_user_id: str
    organization_name: str
    organization_type: str
    official_email: str
    website: str | None
    description: str | None
    contact_person: str | None
    contact_email: str | None
    contact_number: str | None
    designation: str
    purpose: str
    status: str
    reviewed_by_user_id: str | None
    approved_tenant_id: str | None
    approved_organization_id: str | None = None
    review_notes: str | None
    submitted_at: datetime
    reviewed_at: datetime | None
    stage: str
    application: dict
    checks: dict
    history: list
    evidence: list
    warnings: list
    blockers: list = []
    target_id: str | None


def _evidence_rows(db, request_ids):
    return db.query(
        Evidence.request_id, Evidence.id, Evidence.name, Evidence.scan,
        Evidence.processing_status, Evidence.security_report["action"].astext.label("action"),
    ).filter(Evidence.request_id.in_(request_ids))


def _needs_warnings(req, admin):
    return req.stage == "ready" or (admin and req.stage in trust.REVIEW | {"legacy"})


def serialize_org_request(
    req: OrganizationRequest, db: Session, org_ids: dict | None = None, admin=False,
    *, evidence=None, comparisons=None,
) -> OrganizationRequestResponse:
    org_id = org_ids.get(req.approved_tenant_id) if org_ids is not None else None
    if req.approved_tenant_id and org_ids is None:
        tenant = (
            db.query(Tenant.organization_id)
            .filter(Tenant.id == req.approved_tenant_id)
            .first()
        )
        if tenant:
            org_id = tenant[0]

    if evidence is None:
        evidence = _evidence_rows(db, [req.id])

    return OrganizationRequestResponse(
        id=req.id,
        stage=req.stage,
        application=req.application,
        checks=req.checks,
        target_id=req.target_id,
        history=req.history
        if admin
        else [{k: v for k, v in h.items() if k != "note"} for h in req.history],
        evidence=[
            {"id": str(e.id), "name": e.name, "scan": e.scan, "retryable": e.processing_status in ("FAILED", "PENDING"), "action": e.action}
            for e in evidence
        ],
        warnings=trust.flags(db, req, comparisons)
        if _needs_warnings(req, admin)
        else [],
        blockers=trust.approval_blockers(db, req, notes=req.review_notes)
        if admin and req.status == "pending" and req.stage in trust.REVIEW | {"legacy"}
        else [],
        requested_by_user_id=req.requested_by_user_id,
        organization_name=req.organization_name,
        organization_type=req.organization_type,
        official_email=req.official_email,
        website=req.website,
        description=req.description,
        contact_person=req.contact_person,
        contact_email=req.contact_email,
        contact_number=req.contact_number,
        designation=req.designation,
        purpose=req.purpose,
        status=req.status,
        reviewed_by_user_id=req.reviewed_by_user_id,
        approved_tenant_id=req.approved_tenant_id,
        approved_organization_id=org_id,
        review_notes=req.review_notes
        if admin or req.stage in ("rejected", "additional_information_required")
        else None,
        submitted_at=req.submitted_at,
        reviewed_at=req.reviewed_at,
    )


def serialize_requests(rows, db, admin=False):
    ids = {req.approved_tenant_id for req in rows if req.approved_tenant_id}
    org_ids = dict(db.query(Tenant.id, Tenant.organization_id).filter(Tenant.id.in_(ids)).all()) if ids else {}
    if not rows:
        return []
    evidence = {req.id: [] for req in rows}
    for item in _evidence_rows(db, list(evidence)):
        evidence[item.request_id].append(item)
    comparisons = None
    if any(_needs_warnings(req, admin) for req in rows):
        comparisons = trust.comparison_rows(db)
    return [
        serialize_org_request(
            req, db, org_ids, admin, evidence=evidence[req.id], comparisons=comparisons
        )
        for req in rows
    ]


@router.post(
    "",
    response_model=OrganizationRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_request_endpoint(
    payload: OrganizationRequestCreate,
    current_user: Actor,
    db: DB,
) -> OrganizationRequestResponse:
    req = onboarding_service.submit_organization_request(
        db,
        current_user=current_user,
        organization_name=payload.organization_name,
        organization_type=payload.organization_type,
        official_email=payload.official_email,
        website=payload.website,
        contact_person=payload.contact_person,
        contact_email=payload.contact_email,
        contact_number=payload.contact_number,
        description=payload.description,
        designation=payload.designation,
        purpose=payload.purpose,
    )
    return serialize_org_request(req, db)


@router.get("/availability")
def registration_availability(response: Response, db: DB) -> dict[str, bool]:
    response.headers["Cache-Control"] = "no-store"
    return {"accept_requests": onboarding_service.registration_available(db)}


@router.get("/my", response_model=list[OrganizationRequestResponse])
@router.get("/mine", response_model=list[OrganizationRequestResponse])
def list_my_requests_endpoint(
    current_user: Actor,
    db: DB,
) -> list[OrganizationRequestResponse]:
    rows = onboarding_service.list_my_requests(db, user_id=current_user.id)
    return serialize_requests(rows, db)


@router.get("/{request_id}", response_model=OrganizationRequestResponse)
def get_my_request_endpoint(
    request_id: UUID,
    current_user: Actor,
    db: DB,
) -> OrganizationRequestResponse:
    req = onboarding_service.get_my_request(
        db, request_id=request_id, user_id=current_user.id
    )
    return serialize_org_request(req, db)

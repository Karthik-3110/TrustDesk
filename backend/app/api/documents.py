from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core.tenant import (
    OrganizationAccess,
    permitted,
    require_organization_membership,
    require_organization_publisher,
)
from app.db.database import get_db
from app.db.models import Document, DocumentCategory, DocumentVersion
from app.services import document_service, publishing_service
from app.services.audit_service import record_audit_event
from app.services.risk_engine import report_view
from app.services.storage_service import resolve_storage_path

router = APIRouter(
    prefix="/api/organizations/{organization_id}/documents",
    tags=["documents"],
)

profile_router = APIRouter(
    prefix="/api/organizations/{organization_id}/public-profile",
    tags=["organization-public-profile"],
)


class DocumentScanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: str
    organization_id: str
    tenant_id: str
    uploaded_by_user_id: str
    filename: str
    content_type: str | None
    file_size_bytes: int
    extraction_status: str
    page_count: int
    chunk_count: int
    scan_status: str
    risk_level: str
    safe_probability: float | None
    suspicious_probability: float | None
    model_version: str
    screening_summary: str
    suspicious_chunks: list[dict[str, Any]]
    created_at: datetime
    scanned_at: datetime | None
    origin: str
    intended_visibility: str
    review_status: str | None
    archived: bool
    file_available: bool
    version_number: int | None = None
    # Publication workflow fields
    publication_status: str = "draft"
    visibility: str = "internal"
    allow_public_download: bool = False
    public_title: str | None = None
    public_description: str | None = None
    category_id: str | None = None
    tags: list[str] = Field(default_factory=list)
    published_by_user_id: str | None = None
    published_at: datetime | None = None
    unpublished_at: datetime | None = None
    current_version_id: str | None = None
    updated_at: datetime | None = None
    publication_block_reason: str | None = None
    validation: dict | None = None


class CategoryResponse(BaseModel):
    id: str
    name: str
    description: str | None
    is_default: bool
    is_active: bool


class CategoryCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    description: str | None = None


class PublishDocumentRequest(BaseModel):
    public_title: str = Field(..., min_length=2, max_length=255)
    public_description: str = Field(..., min_length=5)
    category_id: UUID | None = None
    tags: list[str] = Field(default_factory=list)
    allow_public_download: bool = False
    access_mode: str = Field(default="anonymous")  # anonymous | authenticated


class MetadataUpdateRequest(BaseModel):
    public_title: str | None = None
    public_description: str | None = None
    category_id: UUID | None = None
    tags: list[str] | None = None
    allow_public_download: bool | None = None
    access_mode: str | None = None


class DocumentVersionResponse(BaseModel):
    id: str
    document_id: str
    version_number: int
    filename: str
    content_type: str | None
    file_size_bytes: int
    checksum_sha256: str
    change_notes: str | None
    extraction_status: str
    page_count: int
    chunk_count: int
    scan_status: str
    risk_level: str
    safe_probability: float | None
    suspicious_probability: float | None
    model_version: str
    screening_summary: str
    suspicious_chunks: list[dict[str, Any]]
    uploaded_by_user_id: str
    uploaded_at: datetime
    approved_by_user_id: str | None
    approved_at: datetime | None
    published_at: datetime | None
    is_current_published: bool


class PublicProfileUpdateRequest(BaseModel):
    description: str | None = None
    industry: str | None = None
    website: str | None = None
    logo_url: str | None = None
    public_contact_email: str | None = None
    public_contact_enabled: bool | None = None
    public_discoverable: bool | None = None
    allow_anonymous_reading: bool | None = None
    slug: str | None = None


def _block_reason(doc: Document, tenant=None) -> str | None:
    if (
        doc.origin == "member"
        and doc.intended_visibility == "public"
        and doc.scan_status == "safe"
        and doc.extraction_status == "completed"
        and doc.publication_status != "published"
        and not doc.archived
    ):
        if tenant is not None:
            elig = publishing_service.portal_eligibility(tenant)
            if not elig["eligible"]:
                return elig["reasons"][0]["message"]
        if not doc.public_title or not doc.public_description:
            return "Add a public title and description before publishing."
    return None


def _to_document_response(
    doc: Document, version_number=None, report=True, tenant=None
) -> DocumentScanResponse:
    return DocumentScanResponse(
        document_id=doc.id,
        origin=doc.origin,
        intended_visibility=doc.intended_visibility,
        archived=doc.archived,
        file_available=bool(resolve_storage_path(doc.storage_key)),
        review_status=doc.review_status,
        version_number=version_number,
        organization_id=doc.organization_id,
        tenant_id=doc.tenant_id,
        uploaded_by_user_id=doc.uploaded_by_user_id,
        filename=doc.filename,
        content_type=doc.content_type,
        file_size_bytes=doc.file_size_bytes,
        extraction_status=doc.extraction_status,
        page_count=doc.page_count,
        chunk_count=doc.chunk_count,
        scan_status=doc.scan_status,
        risk_level=doc.risk_level,
        safe_probability=doc.safe_probability if report else None,
        suspicious_probability=doc.suspicious_probability if report else None,
        model_version=doc.model_version if report else "Restricted",
        screening_summary=doc.screening_summary if report else "Restricted",
        suspicious_chunks=[],
        created_at=doc.created_at,
        scanned_at=doc.scanned_at,
        publication_status=getattr(doc, "publication_status", "draft"),
        visibility=getattr(doc, "visibility", "internal"),
        allow_public_download=bool(getattr(doc, "allow_public_download", False)),
        public_title=getattr(doc, "public_title", None),
        public_description=getattr(doc, "public_description", None),
        category_id=str(doc.category_id) if getattr(doc, "category_id", None) else None,
        tags=list(getattr(doc, "tags", None) or []),
        published_by_user_id=getattr(doc, "published_by_user_id", None),
        published_at=getattr(doc, "published_at", None),
        unpublished_at=getattr(doc, "unpublished_at", None),
        current_version_id=(
            str(doc.current_version_id) if getattr(doc, "current_version_id", None) else None
        ),
        updated_at=getattr(doc, "updated_at", None),
        publication_block_reason=_block_reason(doc, tenant),
    )


def _to_category_response(cat: DocumentCategory) -> CategoryResponse:
    return CategoryResponse(
        id=str(cat.id),
        name=cat.name,
        description=cat.description,
        is_default=cat.is_default,
        is_active=cat.is_active,
    )


def _to_version_response(ver: DocumentVersion) -> DocumentVersionResponse:
    return DocumentVersionResponse(
        id=str(ver.id),
        document_id=ver.document_id,
        version_number=ver.version_number,
        filename=ver.filename,
        content_type=ver.content_type,
        file_size_bytes=ver.file_size_bytes,
        checksum_sha256=ver.checksum_sha256,
        change_notes=ver.change_notes,
        extraction_status=ver.extraction_status,
        page_count=ver.page_count,
        chunk_count=ver.chunk_count,
        scan_status=ver.scan_status,
        risk_level=ver.risk_level,
        safe_probability=ver.safe_probability,
        suspicious_probability=ver.suspicious_probability,
        model_version=ver.model_version,
        screening_summary=ver.screening_summary,
        suspicious_chunks=[],
        uploaded_by_user_id=ver.uploaded_by_user_id,
        uploaded_at=ver.uploaded_at,
        approved_by_user_id=ver.approved_by_user_id,
        approved_at=ver.approved_at,
        published_at=ver.published_at,
        is_current_published=ver.is_current_published,
    )


# ------------------------------------------------------------------
# Categories (must precede /{document_id} route)
# ------------------------------------------------------------------
@router.get("/categories", response_model=list[CategoryResponse])
def list_categories(
    access: OrganizationAccess = Depends(require_organization_membership),
    db: Session = Depends(get_db),
) -> list[CategoryResponse]:
    cats = publishing_service.ensure_default_categories(db, tenant_id=access.tenant.id)
    return [_to_category_response(c) for c in cats if c.is_active]


@router.post(
    "/categories",
    response_model=CategoryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_category(
    payload: CategoryCreateRequest,
    access: OrganizationAccess = Depends(permitted("documents.update")),
    db: Session = Depends(get_db),
) -> CategoryResponse:
    cat = publishing_service.create_category(
        db,
        access=access,
        name=payload.name,
        description=payload.description,
    )
    return _to_category_response(cat)


# ------------------------------------------------------------------
# Upload & listing
# ------------------------------------------------------------------
@router.post(
    "/upload",
    response_model=DocumentScanResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_and_scan_document(
    file: UploadFile = File(...),
    request_id: UUID | None = Form(None),
    intended_visibility: str = Form(default="internal"),
    public_title: str | None = Form(default=None),
    public_description: str | None = Form(default=None),
    category_id: UUID | None = Form(default=None),
    tags: str | None = Form(default=None),
    allow_public_download: bool = Form(default=False),
    require_visitor_login: bool = Form(default=False),
    access: OrganizationAccess = Depends(permitted("documents.upload")),
    db: Session = Depends(get_db),
) -> DocumentScanResponse:
    parsed_tags = [t.strip() for t in tags.split(",") if t.strip()] if tags else []
    doc = document_service.process_document_upload(
        db,
        access=access,
        upload=file,
        request_id=request_id,
        intended_visibility=intended_visibility,
        public_title=public_title,
        public_description=public_description,
        category_id=category_id,
        tags=parsed_tags,
        allow_public_download=allow_public_download,
        require_visitor_login=require_visitor_login,
    )
    return upload_response(db, doc, access)


def upload_response(db, doc, access):
    from app.services.risk_engine import applicant_view

    response = _to_document_response(
        doc,
        report=bool(access.membership and access.membership.role != "member"),
        tenant=access.tenant,
    )
    current = db.get(DocumentVersion, doc.current_version_id) if doc.current_version_id else None
    if current and current.security_report:
        response.validation = applicant_view(current.security_report)
        if current.security_report["blocking_reasons"] and doc.intended_visibility == "public":
            response.publication_block_reason = response.validation["action"]
    return response


@router.get("", response_model=list[DocumentScanResponse])
def list_organization_documents(
    response: Response,
    section: str = Query(
        "all", pattern="^(all|published|internal|drafts|external|review|archived)$"
    ),
    q: str = Query("", max_length=150),
    order: str = "newest",
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    access: OrganizationAccess = Depends(require_organization_membership),
    db: Session = Depends(get_db),
) -> list[DocumentScanResponse]:
    docs = document_service.list_tenant_documents(
        db, access, section, q.strip(), order, page, page_size
    )
    response.headers["X-Has-More"] = str(len(docs) > page_size).lower()
    return [
        _to_document_response(d, v, access.membership.role != "member", tenant=access.tenant)
        for d, v in docs[:page_size]
    ]


@router.get("/{document_id}", response_model=DocumentScanResponse)
def get_organization_document(
    document_id: str,
    access: OrganizationAccess = Depends(require_organization_membership),
    db: Session = Depends(get_db),
) -> DocumentScanResponse:
    doc = document_service.get_tenant_document(db, access=access, document_id=document_id)
    return _to_document_response(
        doc, report=access.membership.role != "member", tenant=access.tenant
    )


@router.get("/{document_id}/preview")
def preview_organization_document(
    document_id: str,
    access: OrganizationAccess = Depends(require_organization_membership),
    db: Session = Depends(get_db),
):
    doc = document_service.get_tenant_document(db, access=access, document_id=document_id)
    if doc.scan_status != "safe" or doc.extraction_status != "completed":
        raise HTTPException(403, "Only successfully screened files can be opened.")
    path = resolve_storage_path(doc.storage_key)
    if path is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stored document file is unavailable.",
        )
    return FileResponse(
        path=str(path),
        media_type=doc.content_type or "application/octet-stream",
        filename=doc.filename,
        content_disposition_type="inline",
    )


# ------------------------------------------------------------------
# Publishing Workflow (owner/admin only)
# ------------------------------------------------------------------
@router.post("/{document_id}/publish", response_model=DocumentScanResponse)
def publish_organization_document(
    document_id: str,
    payload: PublishDocumentRequest,
    access: OrganizationAccess = Depends(require_organization_publisher),
    db: Session = Depends(get_db),
) -> DocumentScanResponse:
    doc = publishing_service.publish_document(
        db,
        access=access,
        document_id=document_id,
        public_title=payload.public_title,
        public_description=payload.public_description,
        category_id=payload.category_id,
        tags=payload.tags,
        allow_public_download=payload.allow_public_download,
        access_mode=payload.access_mode,
    )
    return _to_document_response(doc)


@router.post("/{document_id}/internal", response_model=DocumentScanResponse)
def mark_organization_document_internal(
    document_id: str,
    access: OrganizationAccess = Depends(require_organization_publisher),
    db: Session = Depends(get_db),
) -> DocumentScanResponse:
    doc = publishing_service.mark_document_internal(db, access=access, document_id=document_id)
    return _to_document_response(doc)


@router.post("/{document_id}/unpublish", response_model=DocumentScanResponse)
def unpublish_organization_document(
    document_id: str,
    access: OrganizationAccess = Depends(require_organization_publisher),
    db: Session = Depends(get_db),
) -> DocumentScanResponse:
    doc = publishing_service.unpublish_document(db, access=access, document_id=document_id)
    return _to_document_response(doc)


@router.patch("/{document_id}/metadata", response_model=DocumentScanResponse)
def update_organization_document_metadata(
    document_id: str,
    payload: MetadataUpdateRequest,
    access: OrganizationAccess = Depends(permitted("documents.update")),
    db: Session = Depends(get_db),
) -> DocumentScanResponse:
    doc = publishing_service.update_document_metadata(
        db,
        clear_category="category_id" in payload.model_fields_set and payload.category_id is None,
        access=access,
        document_id=document_id,
        public_title=payload.public_title,
        public_description=payload.public_description,
        category_id=payload.category_id,
        tags=payload.tags,
        allow_public_download=payload.allow_public_download,
        access_mode=payload.access_mode,
    )
    return _to_document_response(doc)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_organization_document(
    document_id: str,
    access: OrganizationAccess = Depends(permitted("documents.delete")),
    db: Session = Depends(get_db),
) -> None:
    publishing_service.delete_document(db, access=access, document_id=document_id)


# ------------------------------------------------------------------
# Versioning
# ------------------------------------------------------------------
@router.get("/{document_id}/versions", response_model=list[DocumentVersionResponse])
def list_organization_document_versions(
    document_id: str,
    access: OrganizationAccess = Depends(permitted("sentinel.read")),
    db: Session = Depends(get_db),
) -> list[DocumentVersionResponse]:
    versions = publishing_service.list_document_versions(db, access=access, document_id=document_id)
    return [_to_version_response(v) for v in versions]


@router.post(
    "/{document_id}/versions",
    response_model=DocumentVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_organization_document_version(
    document_id: str,
    file: UploadFile = File(...),
    request_id: UUID | None = Form(None),
    change_notes: str | None = Form(default=None),
    access: OrganizationAccess = Depends(permitted("documents.update")),
    db: Session = Depends(get_db),
) -> DocumentVersionResponse:
    ver = document_service.process_document_upload(
        db,
        access=access,
        document_id=document_id,
        upload=file,
        request_id=request_id,
        change_notes=change_notes,
    )
    return _to_version_response(ver)


@router.post(
    "/{document_id}/versions/{version_id}/approve",
    response_model=DocumentScanResponse,
)
def approve_organization_document_version(
    document_id: str,
    version_id: UUID,
    access: OrganizationAccess = Depends(require_organization_publisher),
    db: Session = Depends(get_db),
) -> DocumentScanResponse:
    doc = publishing_service.approve_document_version(
        db, access=access, document_id=document_id, version_id=version_id
    )
    return _to_document_response(doc)


# ------------------------------------------------------------------
# Organization Public Profile Settings
# ------------------------------------------------------------------
def _serialize_public_profile(t) -> dict[str, Any]:
    elig = publishing_service.portal_eligibility(t)
    return {
        "organization_id": t.organization_id,
        "name": t.name,
        "slug": t.slug,
        "description": t.description,
        "organization_type": t.organization_type,
        "industry": t.industry or t.organization_type,
        "website": t.website,
        "logo_url": t.logo_url,
        "public_contact_email": t.public_contact_email,
        "public_contact_enabled": bool(t.public_contact_enabled),
        "public_discoverable": bool(t.public_discoverable and t.public_portal_enabled),
        "public_portal_enabled": bool(t.public_portal_enabled),
        "allow_anonymous_reading": bool(t.allow_anonymous_reading),
        "verification": t.verification,
        "status": t.status,
        "portal_eligible": elig["eligible"],
        "portal_blockers": elig["reasons"],
    }


@profile_router.get("")
def get_org_public_profile_settings(
    access: OrganizationAccess = Depends(permitted("organization.update")),
):
    return _serialize_public_profile(access.tenant)


@profile_router.patch("")
def update_org_public_profile_settings(
    payload: PublicProfileUpdateRequest,
    access: OrganizationAccess = Depends(permitted("organization.update")),
    db: Session = Depends(get_db),
):
    t = publishing_service.update_public_profile(
        db,
        access=access,
        description=payload.description,
        industry=payload.industry,
        website=payload.website,
        logo_url=payload.logo_url,
        public_contact_email=payload.public_contact_email,
        public_contact_enabled=payload.public_contact_enabled,
        public_discoverable=payload.public_discoverable,
        allow_anonymous_reading=payload.allow_anonymous_reading,
        slug=payload.slug,
    )
    return _serialize_public_profile(t)


@router.post("/{document_id}/archive")
def archive(
    document_id: str,
    archived: bool = True,
    access: OrganizationAccess = Depends(permitted("documents.delete")),
    db: Session = Depends(get_db),
):
    doc = (
        db.query(Document)
        .filter_by(tenant_id=access.tenant.id, id=document_id)
        .with_for_update()
        .first()
    )
    if not doc:
        raise HTTPException(404, "Document not found.")
    doc.archived = archived
    doc.updated_at = datetime.now(UTC)
    if archived:
        if doc.publication_status == "published":
            doc.publication_status = "unpublished"
            doc.unpublished_at = doc.updated_at
        doc.intended_visibility = doc.visibility = "internal"
        doc.allow_public_download = False
        db.query(DocumentVersion).filter_by(document_id=doc.id).update(
            {"is_current_published": False}
        )
    record_audit_event(
        db,
        tenant_id=doc.tenant_id,
        actor_user_id=access.user.id,
        action="document.archived" if archived else "document.restored",
        entity_type="document",
        entity_id=doc.id,
    )
    db.commit()
    return _to_document_response(doc)


@router.get("/{document_id}/security-report")
def security_report(
    document_id: str,
    version: UUID | None = None,
    access: OrganizationAccess = Depends(permitted("sentinel.read")),
    db: Session = Depends(get_db),
):
    doc = document_service.get_tenant_document(db, access=access, document_id=document_id)
    v = (
        db.query(DocumentVersion)
        .filter_by(
            id=version or doc.current_version_id, document_id=doc.id, tenant_id=doc.tenant_id
        )
        .first()
    )
    if not v:
        raise HTTPException(404, "Version unavailable.")
    return {
        "report": report_view(v.security_report, access, history=True),
        "version_id": v.id,
        "requested_visibility": doc.intended_visibility if doc.origin == "member" else "private",
        "visibility": doc.visibility if v.is_current_published else "internal",
        "publication_status": doc.publication_status if v.id == doc.current_version_id else "unpublished",
        "filename": v.filename,
        "version": v.version_number,
        "id": v.document_id,
        "created": v.uploaded_at,
        "size": v.file_size_bytes,
        "scanned": v.screened_at,
        "type": v.content_type,
    }


@router.post("/{document_id}/rescan")
def rescan(
    document_id: str,
    request: Request,
    version: UUID | None = None,
    clear_review: str | None = None,
    access: OrganizationAccess = Depends(permitted("documents.update")),
    db: Session = Depends(get_db),
):
    from app.services.screening_service import rescreen

    doc = document_service.get_tenant_document(db, access=access, document_id=document_id)
    tid, uid, current = doc.tenant_id, access.user.id, doc.current_version_id
    v = (
        db.query(DocumentVersion)
        .filter_by(id=version or current, tenant_id=tid, document_id=doc.id)
        .first()
    )
    if not v or doc.archived or doc.origin != "member" and not document_service.can_publish(access):
        raise HTTPException(409, "Version unavailable.")
    old = v.security_report or {}
    if clear_review is not None and (
        not version
        or access.membership.role not in ("owner", "admin")
        or old.get("final_decision") != "MANUAL_SECURITY_REVIEW"
        or clear_review != old.get("started")
    ):
        raise HTTPException(403, "Refresh the pending security report before clearance.")
    stamp, vid, updated = v.screened_at, v.id, doc.updated_at
    report = {
        "purpose": "external" if doc.origin == "external" else doc.intended_visibility,
        "requested_login": old.get("requested_login", doc.visibility == "public_authenticated"),
        "requested_download": old.get("requested_download", doc.allow_public_download),
    }
    if doc.publication_status == "published":
        report.update(
            requested_login=doc.visibility == "public_authenticated",
            requested_download=doc.allow_public_download,
        )
    org = access.tenant.organization_id
    result, chunks = rescreen(db, v, report, uid)
    access = permitted("documents.update")(
        require_organization_membership(org, request, access.user, db)
    )
    doc = db.query(Document).filter_by(id=document_id, tenant_id=tid).with_for_update().first()
    v = db.query(DocumentVersion).filter_by(id=vid, tenant_id=tid).with_for_update().first()
    if (
        not access.user.is_active
        or not v
        or not doc
        or v.screened_at != stamp
        or doc.updated_at != updated
        or doc.current_version_id != current
    ):
        raise HTTPException(409, "Document changed. Refresh first.")
    if (
        doc.publication_status == "published" or doc.origin == "external"
    ) and not document_service.can_publish(access):
        raise HTTPException(403, "Publisher access required.")
    peers = (
        db.query(DocumentVersion)
        .filter_by(tenant_id=tid, checksum_sha256=report["sha256"])
        .filter(DocumentVersion.id != vid)
    )
    report["duplicate"] = (
        "UNCHANGED"
        if peers.filter_by(document_id=doc.id).first()
        else "ORGANIZATION"
        if peers.first()
        else "NONE"
    )
    if clear_review is not None and access.membership.role not in ("owner", "admin"):
        raise HTTPException(403, "Security reviewer access required.")
    if clear_review is not None and report["final_decision"] == "MANUAL_SECURITY_REVIEW":
        if (
            old.get("sha256") != report["sha256"]
            or old["sentinel"]["model_version"] != report["sentinel"]["model_version"]
            or old["sentinel"].get("chunks") != report["sentinel"]["chunks"]
        ):
            raise HTTPException(409, "Screening changed. Rescan and inspect the latest result.")
        report.update(review="clear", reviewed_by=str(uid))
        result.update(scan_status="safe", screening_summary="Cleared by an authorized security reviewer.")
    document_service.store_rescan(db, v, report, result, chunks, doc.origin)
    if vid == current:
        publish = bool(
            report["publication_eligible"]
            and document_service.can_publish(access)
            and doc.publication_status == "published"
            and doc.public_title
            and doc.public_description
            and publishing_service.portal_open(access.tenant)
        )
        if not publish and doc.publication_status == "published":
            doc.publication_status = "unpublished"
            doc.visibility = "internal"
        publishing_service.activate_version(db, doc, v, uid, publish)
        if publish:
            doc.visibility = (
                "public_authenticated" if report["requested_login"] else "public_anonymous"
            )
            doc.allow_public_download = report["requested_download"]
        elif (
            doc.intended_visibility == "internal"
            and doc.origin == "member"
            and v.scan_status == "safe"
        ):
            doc.publication_status = "internal"
    record_audit_event(
        db,
        tenant_id=tid,
        actor_user_id=uid,
        action="document.malware_incident"
        if v.security_decision == "QUARANTINE"
        else "document.rescanned",
        entity_type="document",
        entity_id=document_id,
        details={
            "decision": v.security_decision,
            "security_clearance": report.get("review"),
            "version": str(vid),
        },
    )
    db.commit()
    return report_view(report, access)

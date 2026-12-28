from typing import Literal
from uuid import UUID
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, Query
from sqlalchemy.orm import Session

from app.api.documents import _to_document_response
from app.core.config import settings
from app.core.security import get_current_user
from app.core.tenant import OrganizationAccess, require_organization_membership
from app.db.database import get_db
from app.db.models import Tenant, User, Document
from app.services.audit_service import record_audit_event
from app.services.document_service import process_document_upload
from app.services.public_library_service import _public_org_filter
from app.services.screening_service import stage_for

router = APIRouter(prefix="/api", tags=["uploads"])


@router.get("/uploads/limits")
def limits(_: User = Depends(get_current_user)):
    return {
        "files": settings.max_upload_files,
        "bytes": settings.max_upload_bytes,
        "concurrency": settings.upload_concurrency,
    }


@router.get("/uploads/{request_id}")
def progress(request_id: UUID, user: User = Depends(get_current_user)):
    return {"stage": stage_for(user.id, request_id)}


@router.post("/public/organizations/{slug}/submissions", status_code=201)
def submit(
    slug: str,
    file: UploadFile = File(...),
    request_id: UUID | None = Form(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.slug == slug, _public_org_filter()).first()
    if not tenant:
        raise HTTPException(404, "Organization unavailable.")
    doc = process_document_upload(
        db, upload=file, request_id=request_id, access=OrganizationAccess(tenant, None, user)
    )
    return _to_document_response(doc)


@router.get("/me/submissions")
def mine(
    page: int = Query(1, ge=1), user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return [
        dict(row._mapping)
        for row in db.query(
            Document.id,
            Document.filename,
            Document.created_at,
            Document.review_status,
            Document.scan_status,
            Document.extraction_status,
            Tenant.name,
        )
        .join(Tenant, Tenant.id == Document.tenant_id)
        .filter(Document.uploaded_by_user_id == user.id, Document.origin == "external")
        .order_by(Document.created_at.desc(), Document.id)
        .offset((page - 1) * 20)
        .limit(21)
    ]


@router.post("/organizations/{organization_id}/documents/{document_id}/review")
def review(
    document_id: str,
    decision: Literal["reviewed", "declined"],
    access: OrganizationAccess = Depends(require_organization_membership),
    db: Session = Depends(get_db),
):
    if access.membership.role not in {"reviewer", "admin", "owner"}:
        raise HTTPException(403, "Reviewer access required.")
    doc = (
        db.query(Document)
        .filter_by(id=document_id, tenant_id=access.tenant.id, origin="external", archived=False)
        .with_for_update()
        .first()
    )
    if not doc:
        raise HTTPException(404, "Submission not found.")
    doc.review_status = decision
    doc.updated_at = datetime.now(timezone.utc)
    record_audit_event(
        db,
        tenant_id=doc.tenant_id,
        actor_user_id=access.user.id,
        action="submission." + decision,
        entity_type="document",
        entity_id=doc.id,
    )
    db.commit()
    return _to_document_response(doc)

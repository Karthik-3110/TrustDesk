from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, File, UploadFile, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.core.tenant import OrganizationAccess, require_organization_membership
from app.db.database import get_db
from app.db.models import Document
from app.services import document_service

router = APIRouter(
    prefix="/api/organizations/{organization_id}/documents",
    tags=["documents"],
)


class SuspiciousChunkRef(BaseModel):
    chunk_index: int
    page: int | None = None
    char_count: int
    predicted_label: str
    safe_probability: float
    suspicious_probability: float
    risk_level: str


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


def _to_document_response(doc: Document) -> DocumentScanResponse:
    return DocumentScanResponse(
        document_id=doc.id,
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
        safe_probability=doc.safe_probability,
        suspicious_probability=doc.suspicious_probability,
        model_version=doc.model_version,
        screening_summary=doc.screening_summary,
        suspicious_chunks=doc.suspicious_chunks or [],
        created_at=doc.created_at,
        scanned_at=doc.scanned_at,
    )


@router.post(
    "/upload",
    response_model=DocumentScanResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_and_scan_document(
    file: UploadFile = File(...),
    access: OrganizationAccess = Depends(require_organization_membership),
    db: Session = Depends(get_db),
) -> DocumentScanResponse:
    doc = await document_service.process_document_upload(
        db, access=access, upload=file
    )
    return _to_document_response(doc)


@router.get("", response_model=list[DocumentScanResponse])
def list_organization_documents(
    access: OrganizationAccess = Depends(require_organization_membership),
    db: Session = Depends(get_db),
) -> list[DocumentScanResponse]:
    docs = document_service.list_tenant_documents(db, tenant_id=access.tenant.id)
    return [_to_document_response(d) for d in docs]


@router.get("/{document_id}", response_model=DocumentScanResponse)
def get_organization_document(
    document_id: str,
    access: OrganizationAccess = Depends(require_organization_membership),
    db: Session = Depends(get_db),
) -> DocumentScanResponse:
    doc = document_service.get_tenant_document(
        db, tenant_id=access.tenant.id, document_id=document_id
    )
    return _to_document_response(doc)

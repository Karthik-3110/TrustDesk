import logging
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.tenant import OrganizationAccess
from app.db.models import Document
from app.services.audit_service import record_audit_event
from app.services.extraction_service import (
    chunk_extracted_pages,
    extract_text_from_file,
    is_supported_file,
    sanitize_filename,
)
from app.services.sentinel_service import SentinelModelError, sentinel_service

logger = logging.getLogger("trustdesk.documents")


async def process_document_upload(
    db: Session,
    *,
    access: OrganizationAccess,
    upload: UploadFile,
) -> Document:
    """
    Validate, safely store in a temporary directory, extract text, chunk,
    screen via Sentinel, persist metadata in PostgreSQL, and clean up temp files.
    """
    safe_name = sanitize_filename(upload.filename)
    content_type = upload.content_type

    if not is_supported_file(safe_name, content_type):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Unsupported file format. Supported formats: PDF, DOCX, PNG, JPG, WEBP, BMP, TIFF.",
        )

    raw_bytes = await upload.read()
    file_size = len(raw_bytes)
    if file_size == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty (0 bytes).",
        )
    if file_size > settings.max_upload_bytes:
        max_mb = settings.max_upload_bytes // (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds the maximum upload size of {max_mb} MB.",
        )

    # Save strictly inside an ephemeral temp directory with sanitized filename
    with tempfile.TemporaryDirectory(prefix="trustdesk_scan_") as tmp_dir:
        tmp_path = Path(tmp_dir) / safe_name
        tmp_path.write_bytes(raw_bytes)
        extraction = extract_text_from_file(tmp_path)

    now = datetime.now(timezone.utc)
    chunk_count = 0

    if extraction.extraction_status != "completed":
        scan_status = "requires_review"
        risk_level = "REVIEW"
        safe_prob = None
        suspicious_prob = None
        model_version = settings.sentinel_model_version
        screening_summary = (
            extraction.error_detail
            or "Document could not be extracted cleanly; manual review required."
        )
        suspicious_chunks: list[dict] = []
    else:
        chunks = chunk_extracted_pages(extraction.pages)
        chunk_count = len(chunks)
        try:
            agg = sentinel_service.scan_chunks(chunks)
            scan_status = agg["scan_status"]
            risk_level = agg["risk_level"]
            safe_prob = agg["safe_probability"]
            suspicious_prob = agg["suspicious_probability"]
            model_version = agg["model_version"]
            screening_summary = agg["screening_summary"]
            suspicious_chunks = agg["suspicious_chunks"]
        except SentinelModelError as exc:
            logger.error("Sentinel screening unavailable: %s", exc)
            scan_status = "failed"
            risk_level = "REVIEW"
            safe_prob = None
            suspicious_prob = None
            model_version = settings.sentinel_model_version
            screening_summary = (
                "Sentinel screening model is currently unavailable; manual review required."
            )
            suspicious_chunks = []

    doc_record = Document(
        tenant_id=access.tenant.id,
        organization_id=access.tenant.organization_id,
        uploaded_by_user_id=access.user.id,
        filename=safe_name[:255],
        content_type=content_type[:150] if content_type else None,
        file_size_bytes=file_size,
        extraction_status=extraction.extraction_status,
        page_count=extraction.page_count,
        chunk_count=chunk_count,
        scan_status=scan_status,
        risk_level=risk_level,
        safe_probability=safe_prob,
        suspicious_probability=suspicious_prob,
        model_version=model_version,
        screening_summary=screening_summary,
        suspicious_chunks=suspicious_chunks,
        scanned_at=now,
    )

    try:
        db.add(doc_record)
        db.flush()

        record_audit_event(
            db,
            tenant_id=access.tenant.id,
            actor_user_id=access.user.id,
            action="document.uploaded",
            entity_type="document",
            entity_id=doc_record.id,
            details={
                "organization_id": access.tenant.organization_id,
                "filename": doc_record.filename,
                "extraction_status": doc_record.extraction_status,
            },
        )
        record_audit_event(
            db,
            tenant_id=access.tenant.id,
            actor_user_id=access.user.id,
            action="document.scanned",
            entity_type="document",
            entity_id=doc_record.id,
            details={
                "organization_id": access.tenant.organization_id,
                "scan_status": doc_record.scan_status,
                "risk_level": doc_record.risk_level,
                "model_version": doc_record.model_version,
            },
        )
        db.commit()
        db.refresh(doc_record)
        return doc_record
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error saving document scan: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while saving document screening result.",
        ) from exc


def list_tenant_documents(db: Session, *, tenant_id: str) -> list[Document]:
    try:
        return (
            db.query(Document)
            .filter(Document.tenant_id == tenant_id)
            .order_by(Document.created_at.desc())
            .all()
        )
    except SQLAlchemyError as exc:
        logger.error("Database error listing documents: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while loading documents.",
        ) from exc


def get_tenant_document(
    db: Session, *, tenant_id: str, document_id: str
) -> Document:
    try:
        doc_record = (
            db.query(Document)
            .filter(
                Document.id == document_id.strip(),
                Document.tenant_id == tenant_id,
            )
            .first()
        )
    except SQLAlchemyError as exc:
        logger.error("Database error loading document: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable while loading document.",
        ) from exc

    if doc_record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )
    return doc_record

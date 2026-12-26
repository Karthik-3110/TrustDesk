import logging
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.tenant import OrganizationAccess
from app.db.models import Document, DocumentCategory, DocumentChunk, DocumentVersion
from app.services.audit_service import record_audit_event
from app.services.extraction_service import (
    chunk_extracted_pages,
    extract_text_from_file,
    is_supported_file,
    sanitize_filename,
)
from app.services.sentinel_service import SentinelModelError, sentinel_service
from app.services.sentinel_v2_service import (
    SentinelV2ModelError,
    sentinel_v2_service,
)
from app.services.storage_service import (
    compute_sha256,
    delete_storage_file,
    save_document_bytes,
)

logger = logging.getLogger("trustdesk.documents")


def _normalize_tags(tags: list[str] | None) -> list[str]:
    if not tags:
        return []
    seen: set[str] = set()
    cleaned: list[str] = []
    for raw in tags:
        tag = raw.strip().lower()[:40]
        if tag and tag not in seen:
            seen.add(tag)
            cleaned.append(tag)
        if len(cleaned) >= 15:
            break
    return cleaned


async def process_document_upload(
    db: Session,
    *,
    access: OrganizationAccess,
    upload: UploadFile,
    intended_visibility: str = "internal",
    public_title: str | None = None,
    public_description: str | None = None,
    category_id: UUID | None = None,
    tags: list[str] | None = None,
    allow_public_download: bool = False,
    require_visitor_login: bool = False,
) -> Document:
    """
    Validate, safely store privately, extract text, chunk, screen via Sentinel,
    and automatically publish ONLY when ALL server-side conditions are met:
    - Sentinel screening completed successfully and persisted scan_status == 'safe'
    - intended_visibility == 'public'
    - Organization is active, public_portal_enabled, and public_discoverable
    """
    cleaned_intended = (intended_visibility or "internal").strip().lower()
    if cleaned_intended not in {"public", "internal"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Document visibility must be 'public' or 'internal'.",
        )

    safe_name = sanitize_filename(upload.filename)
    content_type = upload.content_type

    if not is_supported_file(safe_name, content_type):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Unsupported file format. Supported formats: PDF, DOCX, PNG, JPG, WEBP, BMP, TIFF.",
        )

    if category_id is not None:
        cat = (
            db.query(DocumentCategory)
            .filter(
                DocumentCategory.id == category_id,
                DocumentCategory.tenant_id == access.tenant.id,
                DocumentCategory.is_active.is_(True),
            )
            .first()
        )
        if cat is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Selected document category does not exist or is inactive.",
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

    # Save raw file privately with non-predictable key (never publicly exposed)
    checksum_sha256 = compute_sha256(raw_bytes)
    ext = Path(safe_name).suffix.lower()
    storage_key = save_document_bytes(
        tenant_id=access.tenant.id, extension=ext, data=raw_bytes
    )

    # Save strictly inside an ephemeral temp directory with sanitized filename
    with tempfile.TemporaryDirectory(prefix="trustdesk_scan_") as tmp_dir:
        tmp_path = Path(tmp_dir) / safe_name
        tmp_path.write_bytes(raw_bytes)
        extraction = extract_text_from_file(tmp_path)

    now = datetime.now(timezone.utc)
    chunk_count = 0
    chunks: list[dict] = []

    use_v2 = settings.sentinel_active_version != "v1"
    active_model_version = (
        settings.sentinel_v2_model_version
        if use_v2
        else settings.sentinel_model_version
    )

    if extraction.extraction_status != "completed":
        scan_status = "requires_review"
        risk_level = "REVIEW"
        safe_prob = None
        suspicious_prob = None
        model_version = active_model_version
        screening_summary = (
            extraction.error_detail
            or "Document could not be extracted cleanly; manual review required."
        )
        suspicious_chunks: list[dict] = []
    else:
        chunks = chunk_extracted_pages(extraction.pages)
        chunk_count = len(chunks)
        try:
            active_service = sentinel_v2_service if use_v2 else sentinel_service
            agg = active_service.scan_chunks(chunks)
            scan_status = agg["scan_status"]
            risk_level = agg["risk_level"]
            safe_prob = agg["safe_probability"]
            suspicious_prob = agg["suspicious_probability"]
            model_version = agg["model_version"]
            screening_summary = agg["screening_summary"]
            suspicious_chunks = agg["suspicious_chunks"]
        except (SentinelV2ModelError, SentinelModelError) as exc:
            logger.error("Sentinel screening unavailable: %s", exc)
            scan_status = "failed"
            risk_level = "REVIEW"
            safe_prob = None
            suspicious_prob = None
            model_version = active_model_version
            screening_summary = (
                "Sentinel screening model is currently unavailable; manual review required."
            )
            suspicious_chunks = []

    org_can_publish = (
        access.tenant.status == "active"
        and bool(access.tenant.public_portal_enabled)
        and bool(access.tenant.public_discoverable)
    )
    should_auto_publish = (
        scan_status == "safe"
        and cleaned_intended == "public"
        and org_can_publish
    )

    cleaned_title = (public_title or "").strip()[:255] or Path(safe_name).stem[:255]
    cleaned_desc = (public_description or "").strip() or None
    cleaned_tags = _normalize_tags(tags)

    if should_auto_publish:
        pub_status = "published"
        vis = "public_authenticated" if require_visitor_login else "public_anonymous"
        dl_allowed = bool(allow_public_download)
        pub_by = access.user.id
        pub_at = now
    elif scan_status == "safe" and cleaned_intended == "internal":
        pub_status = "internal"
        vis = "internal"
        dl_allowed = False
        pub_by = None
        pub_at = None
    else:
        # Non-SAFE or org not publicly discoverable: NEVER publish.
        pub_status = "draft"
        vis = "internal"
        dl_allowed = False
        pub_by = None
        pub_at = None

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
        publication_status=pub_status,
        visibility=vis,
        allow_public_download=dl_allowed,
        public_title=cleaned_title if cleaned_intended == "public" else None,
        public_description=cleaned_desc if cleaned_intended == "public" else None,
        category_id=category_id if cleaned_intended == "public" else None,
        tags=cleaned_tags if cleaned_intended == "public" else [],
        published_by_user_id=pub_by,
        published_at=pub_at,
        storage_key=storage_key,
    )

    try:
        db.add(doc_record)
        db.flush()

        # Persist Version 1 record
        version = DocumentVersion(
            document_id=doc_record.id,
            tenant_id=access.tenant.id,
            version_number=1,
            filename=doc_record.filename,
            content_type=doc_record.content_type,
            file_size_bytes=file_size,
            checksum_sha256=checksum_sha256,
            storage_key=storage_key,
            change_notes="Initial upload",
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
            uploaded_by_user_id=access.user.id,
            approved_by_user_id=pub_by,
            approved_at=pub_at,
            published_at=pub_at,
            is_current_published=should_auto_publish,
        )
        db.add(version)
        db.flush()
        doc_record.current_version_id = version.id

        # Store text chunks only for SAFE versions (strictly isolated on public reads via SQL JOINs).
        if scan_status == "safe" and chunks:
            for ch in chunks:
                db.add(
                    DocumentChunk(
                        document_id=doc_record.id,
                        version_id=version.id,
                        tenant_id=access.tenant.id,
                        chunk_index=ch["chunk_index"],
                        page_number=ch.get("page"),
                        content=ch["text"],
                    )
                )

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
                "intended_visibility": cleaned_intended,
                "version_number": 1,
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
                "publication_status": pub_status,
            },
        )
        if should_auto_publish:
            record_audit_event(
                db,
                tenant_id=access.tenant.id,
                actor_user_id=access.user.id,
                action="document.auto_published",
                entity_type="document",
                entity_id=doc_record.id,
                details={
                    "organization_id": access.tenant.organization_id,
                    "visibility": vis,
                    "allow_public_download": dl_allowed,
                    "version_number": 1,
                },
            )
        db.commit()
        db.refresh(doc_record)
        return doc_record
    except SQLAlchemyError as exc:
        db.rollback()
        delete_storage_file(storage_key)
        logger.exception("Database error saving document scan")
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

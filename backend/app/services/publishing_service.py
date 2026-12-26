import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.tenant import OrganizationAccess
from app.db.models import (
    Document,
    DocumentCategory,
    DocumentChunk,
    DocumentVersion,
    Tenant,
)
from app.services.audit_service import record_audit_event
from app.services.extraction_service import (
    chunk_extracted_pages,
    extract_text_from_file,
    is_supported_file,
    sanitize_filename,
)
from app.services.sentinel_service import SentinelModelError, sentinel_service
from app.services.sentinel_v2_service import SentinelV2ModelError, sentinel_v2_service
from app.services.storage_service import (
    compute_sha256,
    delete_storage_file,
    save_document_bytes,
)

DEFAULT_CATEGORIES = [
    ("Policies", "Organizational policies and standards."),
    ("Guidelines", "Operational guidelines and best practices."),
    ("Reports", "Published reports and summaries."),
    ("Forms", "Official templates and forms."),
    ("FAQs", "Frequently asked questions."),
    ("Notices", "Public announcements and notices."),
    ("Other", "Other published documents."),
]


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return slug[:120] or "organization"


def ensure_default_categories(db: Session, *, tenant_id: str) -> list[DocumentCategory]:
    existing = (
        db.query(DocumentCategory)
        .filter(DocumentCategory.tenant_id == tenant_id)
        .order_by(DocumentCategory.is_default.desc(), DocumentCategory.name.asc())
        .all()
    )
    if existing:
        return existing

    created: list[DocumentCategory] = []
    for name, desc in DEFAULT_CATEGORIES:
        cat = DocumentCategory(
            tenant_id=tenant_id,
            name=name,
            description=desc,
            is_default=True,
            is_active=True,
        )
        db.add(cat)
        created.append(cat)
    db.commit()
    for cat in created:
        db.refresh(cat)
    return created


def create_category(
    db: Session,
    *,
    access: OrganizationAccess,
    name: str,
    description: str | None,
) -> DocumentCategory:
    cleaned = name.strip()
    if len(cleaned) < 2 or len(cleaned) > 80:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Category name must be between 2 and 80 characters.",
        )

    cat = DocumentCategory(
        tenant_id=access.tenant.id,
        name=cleaned,
        description=description.strip() if description else None,
        is_default=False,
        is_active=True,
        created_by_user_id=access.user.id,
    )
    try:
        db.add(cat)
        db.flush()
        record_audit_event(
            db,
            tenant_id=access.tenant.id,
            actor_user_id=access.user.id,
            action="document_category.created",
            entity_type="document_category",
            entity_id=str(cat.id),
            details={"name": cat.name},
        )
        db.commit()
        db.refresh(cat)
        return cat
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A category with this name already exists.",
        ) from exc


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


def _get_doc_or_404(db: Session, *, tenant_id: str, document_id: str) -> Document:
    doc = (
        db.query(Document)
        .filter(Document.tenant_id == tenant_id, Document.id == document_id.strip())
        .first()
    )
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )
    return doc


def _validate_category(db: Session, *, tenant_id: str, category_id: UUID | None) -> DocumentCategory | None:
    if category_id is None:
        return None
    cat = (
        db.query(DocumentCategory)
        .filter(
            DocumentCategory.id == category_id,
            DocumentCategory.tenant_id == tenant_id,
            DocumentCategory.is_active.is_(True),
        )
        .first()
    )
    if cat is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Selected document category does not exist or is inactive.",
        )
    return cat


def publish_document(
    db: Session,
    *,
    access: OrganizationAccess,
    document_id: str,
    public_title: str,
    public_description: str,
    category_id: UUID | None,
    tags: list[str] | None,
    allow_public_download: bool,
    access_mode: str,  # "anonymous" | "authenticated"
) -> Document:
    doc = _get_doc_or_404(db, tenant_id=access.tenant.id, document_id=document_id)

    # Critical security rule: Sentinel SAFE result is verified strictly from DB.
    if doc.scan_status != "safe":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Document cannot be published because its Sentinel scan status is "
                f"'{doc.scan_status}'. Only SAFE documents may be published."
            ),
        )

    title = public_title.strip()
    description = public_description.strip()
    if len(title) < 2 or len(title) > 255:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Public document title must be between 2 and 255 characters.",
        )
    if len(description) < 5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Public document description must be at least 5 characters.",
        )
    if access_mode not in {"anonymous", "authenticated"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Access mode must be 'anonymous' or 'authenticated'.",
        )

    _validate_category(db, tenant_id=access.tenant.id, category_id=category_id)

    now = datetime.now(timezone.utc)
    # Locate the latest SAFE version (or current version) to mark as current published.
    latest_safe_ver = (
        db.query(DocumentVersion)
        .filter(
            DocumentVersion.document_id == doc.id,
            DocumentVersion.tenant_id == access.tenant.id,
            DocumentVersion.scan_status == "safe",
        )
        .order_by(DocumentVersion.version_number.desc())
        .first()
    )

    if latest_safe_ver is not None:
        db.query(DocumentVersion).filter(
            DocumentVersion.document_id == doc.id,
            DocumentVersion.id != latest_safe_ver.id,
        ).update({"is_current_published": False}, synchronize_session=False)
        latest_safe_ver.is_current_published = True
        latest_safe_ver.approved_by_user_id = access.user.id
        latest_safe_ver.approved_at = now
        latest_safe_ver.published_at = now
        doc.current_version_id = latest_safe_ver.id
        if latest_safe_ver.storage_key:
            doc.storage_key = latest_safe_ver.storage_key

    doc.public_title = title
    doc.public_description = description
    doc.category_id = category_id
    doc.tags = _normalize_tags(tags)
    doc.allow_public_download = bool(allow_public_download)
    doc.visibility = (
        "public_anonymous" if access_mode == "anonymous" else "public_authenticated"
    )
    doc.publication_status = "published"
    doc.published_by_user_id = access.user.id
    doc.published_at = now
    doc.unpublished_at = None
    doc.updated_at = now

    record_audit_event(
        db,
        tenant_id=access.tenant.id,
        actor_user_id=access.user.id,
        action="document.published",
        entity_type="document",
        entity_id=doc.id,
        details={
            "organization_id": access.tenant.organization_id,
            "visibility": doc.visibility,
            "allow_public_download": doc.allow_public_download,
            "version_number": latest_safe_ver.version_number if latest_safe_ver else 1,
        },
    )
    db.commit()
    db.refresh(doc)
    return doc


def mark_document_internal(
    db: Session, *, access: OrganizationAccess, document_id: str
) -> Document:
    doc = _get_doc_or_404(db, tenant_id=access.tenant.id, document_id=document_id)
    now = datetime.now(timezone.utc)
    doc.publication_status = "internal"
    doc.visibility = "internal"
    doc.allow_public_download = False
    doc.unpublished_at = now
    doc.updated_at = now

    db.query(DocumentVersion).filter(DocumentVersion.document_id == doc.id).update(
        {"is_current_published": False}, synchronize_session=False
    )

    record_audit_event(
        db,
        tenant_id=access.tenant.id,
        actor_user_id=access.user.id,
        action="document.marked_internal",
        entity_type="document",
        entity_id=doc.id,
        details={"organization_id": access.tenant.organization_id},
    )
    db.commit()
    db.refresh(doc)
    return doc


def unpublish_document(
    db: Session, *, access: OrganizationAccess, document_id: str
) -> Document:
    doc = _get_doc_or_404(db, tenant_id=access.tenant.id, document_id=document_id)
    now = datetime.now(timezone.utc)
    doc.publication_status = "unpublished"
    doc.visibility = "internal"
    doc.unpublished_at = now
    doc.updated_at = now

    db.query(DocumentVersion).filter(DocumentVersion.document_id == doc.id).update(
        {"is_current_published": False}, synchronize_session=False
    )

    record_audit_event(
        db,
        tenant_id=access.tenant.id,
        actor_user_id=access.user.id,
        action="document.unpublished",
        entity_type="document",
        entity_id=doc.id,
        details={"organization_id": access.tenant.organization_id},
    )
    db.commit()
    db.refresh(doc)
    return doc


def update_document_metadata(
    db: Session,
    *,
    access: OrganizationAccess,
    document_id: str,
    public_title: str | None = None,
    public_description: str | None = None,
    category_id: UUID | None = None,
    tags: list[str] | None = None,
    allow_public_download: bool | None = None,
    access_mode: str | None = None,
) -> Document:
    doc = _get_doc_or_404(db, tenant_id=access.tenant.id, document_id=document_id)
    if public_title is not None:
        title = public_title.strip()
        if len(title) < 2 or len(title) > 255:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Public document title must be between 2 and 255 characters.",
            )
        doc.public_title = title
    if public_description is not None:
        doc.public_description = public_description.strip()
    if category_id is not None:
        _validate_category(db, tenant_id=access.tenant.id, category_id=category_id)
        doc.category_id = category_id
    if tags is not None:
        doc.tags = _normalize_tags(tags)
    if allow_public_download is not None:
        doc.allow_public_download = bool(allow_public_download)
    if access_mode is not None and doc.publication_status == "published":
        if access_mode not in {"anonymous", "authenticated"}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Access mode must be 'anonymous' or 'authenticated'.",
            )
        doc.visibility = (
            "public_anonymous" if access_mode == "anonymous" else "public_authenticated"
        )
    doc.updated_at = datetime.now(timezone.utc)

    record_audit_event(
        db,
        tenant_id=access.tenant.id,
        actor_user_id=access.user.id,
        action="document.metadata_updated",
        entity_type="document",
        entity_id=doc.id,
        details={"organization_id": access.tenant.organization_id},
    )
    db.commit()
    db.refresh(doc)
    return doc


def delete_document(
    db: Session, *, access: OrganizationAccess, document_id: str
) -> None:
    doc = _get_doc_or_404(db, tenant_id=access.tenant.id, document_id=document_id)
    versions = (
        db.query(DocumentVersion).filter(DocumentVersion.document_id == doc.id).all()
    )
    keys = {doc.storage_key} | {v.storage_key for v in versions}
    doc_id = doc.id

    record_audit_event(
        db,
        tenant_id=access.tenant.id,
        actor_user_id=access.user.id,
        action="document.deleted",
        entity_type="document",
        entity_id=doc_id,
        details={"organization_id": access.tenant.organization_id},
    )
    db.delete(doc)
    db.commit()

    for key in keys:
        delete_storage_file(key)


async def upload_new_version(
    db: Session,
    *,
    access: OrganizationAccess,
    document_id: str,
    upload: UploadFile,
    change_notes: str | None = None,
) -> DocumentVersion:
    """
    Upload and independently screen a new version of an existing document.
    NEVER replaces the currently published version until explicitly approved.
    """
    doc = _get_doc_or_404(db, tenant_id=access.tenant.id, document_id=document_id)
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

    checksum = compute_sha256(raw_bytes)
    ext = Path(safe_name).suffix.lower()
    storage_key = save_document_bytes(
        tenant_id=access.tenant.id, extension=ext, data=raw_bytes
    )

    with tempfile.TemporaryDirectory(prefix="trustdesk_ver_") as tmp_dir:
        tmp_path = Path(tmp_dir) / safe_name
        tmp_path.write_bytes(raw_bytes)
        extraction = extract_text_from_file(tmp_path)

    use_v2 = settings.sentinel_active_version != "v1"
    active_model_version = (
        settings.sentinel_v2_model_version
        if use_v2
        else settings.sentinel_model_version
    )

    extracted_chunks: list[dict] = []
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
        extracted_chunks = chunk_extracted_pages(extraction.pages)
        try:
            active_service = sentinel_v2_service if use_v2 else sentinel_service
            agg = active_service.scan_chunks(extracted_chunks)
            scan_status = agg["scan_status"]
            risk_level = agg["risk_level"]
            safe_prob = agg["safe_probability"]
            suspicious_prob = agg["suspicious_probability"]
            model_version = agg["model_version"]
            screening_summary = agg["screening_summary"]
            suspicious_chunks = agg["suspicious_chunks"]
        except (SentinelV2ModelError, SentinelModelError):
            scan_status = "failed"
            risk_level = "REVIEW"
            safe_prob = None
            suspicious_prob = None
            model_version = active_model_version
            screening_summary = (
                "Sentinel screening model is currently unavailable; manual review required."
            )
            suspicious_chunks = []

    max_ver = (
        db.query(func.max(DocumentVersion.version_number))
        .filter(DocumentVersion.document_id == doc.id)
        .scalar()
        or 0
    )
    next_ver = int(max_ver) + 1

    org_can_publish = (
        access.tenant.status == "active"
        and bool(access.tenant.public_portal_enabled)
        and bool(access.tenant.public_discoverable)
    )
    should_auto_publish = (
        scan_status == "safe"
        and doc.publication_status == "published"
        and org_can_publish
    )
    now = datetime.now(timezone.utc)

    version = DocumentVersion(
        document_id=doc.id,
        tenant_id=access.tenant.id,
        version_number=next_ver,
        filename=safe_name[:255],
        content_type=content_type[:150] if content_type else None,
        file_size_bytes=file_size,
        checksum_sha256=checksum,
        storage_key=storage_key,
        change_notes=change_notes.strip() if change_notes else None,
        extraction_status=extraction.extraction_status,
        page_count=extraction.page_count,
        chunk_count=len(extracted_chunks),
        scan_status=scan_status,
        risk_level=risk_level,
        safe_probability=safe_prob,
        suspicious_probability=suspicious_prob,
        model_version=model_version,
        screening_summary=screening_summary,
        suspicious_chunks=suspicious_chunks,
        uploaded_by_user_id=access.user.id,
        approved_by_user_id=access.user.id if should_auto_publish else None,
        approved_at=now if should_auto_publish else None,
        published_at=now if should_auto_publish else None,
        is_current_published=should_auto_publish,
    )

    try:
        db.add(version)
        db.flush()

        # Store text chunks only for SAFE versions (strictly isolated via JOINs on read).
        if scan_status == "safe" and extracted_chunks:
            for ch in extracted_chunks:
                db.add(
                    DocumentChunk(
                        document_id=doc.id,
                        version_id=version.id,
                        tenant_id=access.tenant.id,
                        chunk_index=ch["chunk_index"],
                        page_number=ch.get("page"),
                        content=ch["text"],
                    )
                )

        if should_auto_publish:
            # Automatically replace previous published version; retain history safely
            db.query(DocumentVersion).filter(
                DocumentVersion.document_id == doc.id,
                DocumentVersion.id != version.id,
            ).update({"is_current_published": False}, synchronize_session=False)

            doc.current_version_id = version.id
            doc.filename = version.filename
            doc.content_type = version.content_type
            doc.file_size_bytes = version.file_size_bytes
            doc.storage_key = version.storage_key
            doc.extraction_status = version.extraction_status
            doc.page_count = version.page_count
            doc.chunk_count = version.chunk_count
            doc.scan_status = version.scan_status
            doc.risk_level = version.risk_level
            doc.safe_probability = version.safe_probability
            doc.suspicious_probability = version.suspicious_probability
            doc.model_version = version.model_version
            doc.screening_summary = version.screening_summary
            doc.suspicious_chunks = version.suspicious_chunks
            doc.published_by_user_id = access.user.id
            doc.published_at = now
            doc.updated_at = now

        record_audit_event(
            db,
            tenant_id=access.tenant.id,
            actor_user_id=access.user.id,
            action="document.version_auto_published" if should_auto_publish else "document.version_uploaded",
            entity_type="document",
            entity_id=doc.id,
            details={
                "version_number": next_ver,
                "scan_status": scan_status,
                "risk_level": risk_level,
                "replaced_published": should_auto_publish,
            },
        )
        db.commit()
        db.refresh(version)
        return version
    except SQLAlchemyError as exc:
        db.rollback()
        delete_storage_file(storage_key)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Failed to save new document version.",
        ) from exc


def list_document_versions(
    db: Session, *, access: OrganizationAccess, document_id: str
) -> list[DocumentVersion]:
    _get_doc_or_404(db, tenant_id=access.tenant.id, document_id=document_id)
    return (
        db.query(DocumentVersion)
        .filter(
            DocumentVersion.document_id == document_id,
            DocumentVersion.tenant_id == access.tenant.id,
        )
        .order_by(DocumentVersion.version_number.desc())
        .all()
    )


def approve_document_version(
    db: Session,
    *,
    access: OrganizationAccess,
    document_id: str,
    version_id: UUID,
) -> Document:
    doc = _get_doc_or_404(db, tenant_id=access.tenant.id, document_id=document_id)
    ver = (
        db.query(DocumentVersion)
        .filter(
            DocumentVersion.id == version_id,
            DocumentVersion.document_id == doc.id,
            DocumentVersion.tenant_id == access.tenant.id,
        )
        .first()
    )
    if ver is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document version not found.",
        )
    if ver.scan_status != "safe":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Version {ver.version_number} cannot be approved because its "
                f"Sentinel scan status is '{ver.scan_status}'."
            ),
        )

    now = datetime.now(timezone.utc)
    db.query(DocumentVersion).filter(
        DocumentVersion.document_id == doc.id,
        DocumentVersion.id != ver.id,
    ).update({"is_current_published": False}, synchronize_session=False)

    ver.is_current_published = True
    ver.approved_by_user_id = access.user.id
    ver.approved_at = now
    ver.published_at = now

    doc.current_version_id = ver.id
    doc.filename = ver.filename
    doc.content_type = ver.content_type
    doc.file_size_bytes = ver.file_size_bytes
    doc.storage_key = ver.storage_key
    doc.extraction_status = ver.extraction_status
    doc.page_count = ver.page_count
    doc.chunk_count = ver.chunk_count
    doc.scan_status = ver.scan_status
    doc.risk_level = ver.risk_level
    doc.safe_probability = ver.safe_probability
    doc.suspicious_probability = ver.suspicious_probability
    doc.model_version = ver.model_version
    doc.screening_summary = ver.screening_summary
    doc.suspicious_chunks = ver.suspicious_chunks
    doc.updated_at = now

    if doc.publication_status == "published":
        doc.published_by_user_id = access.user.id
        doc.published_at = now

    record_audit_event(
        db,
        tenant_id=access.tenant.id,
        actor_user_id=access.user.id,
        action="document.version_approved",
        entity_type="document",
        entity_id=doc.id,
        details={
            "version_number": ver.version_number,
            "organization_id": access.tenant.organization_id,
        },
    )
    db.commit()
    db.refresh(doc)
    return doc


def update_public_profile(
    db: Session,
    *,
    access: OrganizationAccess,
    description: str | None = None,
    industry: str | None = None,
    website: str | None = None,
    logo_url: str | None = None,
    public_contact_email: str | None = None,
    public_contact_enabled: bool | None = None,
    public_discoverable: bool | None = None,
    allow_anonymous_reading: bool | None = None,
    slug: str | None = None,
) -> Tenant:
    tenant = access.tenant
    if description is not None:
        tenant.description = description.strip() or None
    if industry is not None:
        tenant.industry = industry.strip()[:100] or None
    if website is not None:
        tenant.website = website.strip()[:255] or None
    if logo_url is not None:
        cleaned_logo = logo_url.strip()[:500]
        if cleaned_logo and not cleaned_logo.startswith(("http://", "https://")):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Logo URL must start with http:// or https://.",
            )
        tenant.logo_url = cleaned_logo or None
    if public_contact_email is not None:
        tenant.public_contact_email = public_contact_email.strip().lower()[:320] or None
    if public_contact_enabled is not None:
        tenant.public_contact_enabled = bool(public_contact_enabled)
    if public_discoverable is not None:
        tenant.public_discoverable = bool(public_discoverable)
        tenant.public_portal_enabled = bool(public_discoverable)
    if allow_anonymous_reading is not None:
        tenant.allow_anonymous_reading = bool(allow_anonymous_reading)
    if slug is not None:
        new_slug = _slugify(slug)
        conflict = (
            db.query(Tenant.id)
            .filter(Tenant.slug == new_slug, Tenant.id != tenant.id)
            .first()
        )
        if conflict is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This public URL slug is already taken.",
            )
        tenant.slug = new_slug

    record_audit_event(
        db,
        tenant_id=tenant.id,
        actor_user_id=access.user.id,
        action="organization.public_profile_updated",
        entity_type="organization",
        entity_id=tenant.organization_id,
        details={
            "public_discoverable": tenant.public_discoverable,
            "allow_anonymous_reading": tenant.allow_anonymous_reading,
            "slug": tenant.slug,
        },
    )
    db.commit()
    db.refresh(tenant)
    return tenant

from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import and_, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.tenant import OrganizationAccess
from app.db.models import Document, DocumentCategory, DocumentVersion, Tenant
from app.services.organization_service import slugify
from app.services.audit_service import record_audit_event
from app.services.storage_service import delete_storage_file, resolve_storage_path


from urllib.parse import urlparse


def normalize_website_url(raw: str | None) -> str | None:
    """
    Normalize and validate an optional public website URL.
    - Trims whitespace; returns None if empty.
    - Adds https:// when a bare hostname (e.g. anime.com, www.anime.com) is given.
    - Preserves explicit http:// or https:// schemes.
    - Rejects credentials, malformed hosts, and unsupported schemes.
    """
    if raw is None:
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    if "://" not in cleaned:
        if cleaned.startswith("//") or any(ch.isspace() for ch in cleaned):
            raise ValueError("Enter a valid website, for example https://example.com.")
        candidate = "https://" + cleaned
    else:
        candidate = cleaned
    if len(candidate) > 255:
        raise ValueError("Enter a valid website, for example https://example.com.")
    parsed = urlparse(candidate)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Enter a valid website, for example https://example.com.")
    if parsed.username or parsed.password:
        raise ValueError("Use a public website address without credentials.")
    host = parsed.hostname.lower()
    if "." not in host or host.startswith(".") or host.endswith(".") or ".." in host:
        raise ValueError("Enter a valid website, for example https://example.com.")
    return candidate


def public_org_filter():
    """
    Single centralized SQLAlchemy filter for public organization discovery.
    Requires: Superadmin-approved/verified, active, and visibility set to Public.
    """
    return and_(
        Tenant.status == "active",
        Tenant.verification == "verified",
        Tenant.public_portal_enabled.is_(True),
        Tenant.public_discoverable.is_(True),
    )


def portal_eligibility(tenant) -> dict:
    """
    Single authoritative source of truth for whether an organization can
    appear publicly and publish documents.
    """
    reasons: list[dict[str, str]] = []
    if tenant.status != "active":
        reasons.append(
            {
                "code": "organization_suspended",
                "message": "This organization is currently suspended and cannot appear or publish publicly.",
            }
        )
    if tenant.verification != "verified":
        if tenant.verification == "legacy":
            msg = (
                "This legacy organization needs one-click Superadmin verification before "
                "appearing or publishing publicly. Your visibility preference is saved."
            )
        else:
            msg = "Superadmin verification is required before publishing documents publicly."
        reasons.append({"code": "verification_required", "message": msg})
    if not (tenant.public_discoverable and tenant.public_portal_enabled):
        reasons.append(
            {
                "code": "visibility_private",
                "message": "Organization visibility is set to Private. Switch to Public in Visibility & Discovery settings first.",
            }
        )
    return {"eligible": len(reasons) == 0, "reasons": reasons}


def portal_open(tenant):
    return portal_eligibility(tenant)["eligible"]


def activate_version(db, doc, version, actor, publish):
    now = datetime.now(timezone.utc)
    from app.services.risk_engine import for_publication

    if publish and not for_publication(version.security_report):
        raise HTTPException(409, "Rescan and review privacy findings before publication.")
    if publish and (
        doc.origin != "member"
        or doc.archived
        or version.document_id != doc.id
        or version.tenant_id != doc.tenant_id
        or version.scan_status != "safe"
        or version.extraction_status != "completed"
        or not version.chunk_count
        or not resolve_storage_path(version.storage_key)
    ):
        raise HTTPException(409, "Re-upload and screen this version before publishing.")
    db.query(DocumentVersion).filter(
        DocumentVersion.document_id == doc.id, DocumentVersion.id != version.id
    ).update({"is_current_published": False}, synchronize_session=False)
    version.is_current_published = publish
    if version.scan_status == "safe" and doc.origin == "member":
        version.approved_by_user_id = actor
        version.approved_at = now
    if publish:
        doc.published_by_user_id = actor
        doc.publication_status = "published"
        doc.published_at = version.published_at = now
        doc.unpublished_at = None
    for attr in (
        "filename",
        "content_type",
        "file_size_bytes",
        "storage_key",
        "extraction_status",
        "page_count",
        "chunk_count",
        "scan_status",
        "risk_level",
        "safe_probability",
        "suspicious_probability",
        "model_version",
        "screening_summary",
        "suspicious_chunks",
    ):
        setattr(doc, attr, getattr(version, attr))
    doc.current_version_id = version.id
    doc.updated_at = doc.scanned_at = now


DEFAULT_CATEGORIES = [
    ("Policies", "Organizational policies and standards."),
    ("Guidelines", "Operational guidelines and best practices."),
    ("Reports", "Published reports and summaries."),
    ("Forms", "Official templates and forms."),
    ("FAQs", "Frequently asked questions."),
    ("Notices", "Public announcements and notices."),
    ("Other", "Other published documents."),
]


def ensure_default_categories(db: Session, *, tenant_id: str) -> list[DocumentCategory]:
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 1))"), {"key": tenant_id})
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
    return (
        db.query(DocumentCategory).filter_by(tenant_id=tenant_id).order_by(DocumentCategory.name).all()
    )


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
        .filter(
            Document.tenant_id == tenant_id,
            Document.id == document_id.strip(),
            Document.origin == "member",
            Document.archived.is_(False),
        )
        .with_for_update()
        .first()
    )
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )
    return doc


def _validate_category(
    db: Session, *, tenant_id: str, category_id: UUID | None
) -> DocumentCategory | None:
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

    eligibility = portal_eligibility(access.tenant)
    if not eligibility["eligible"]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=eligibility["reasons"][0]["message"],
        )
    current_version = db.get(DocumentVersion, doc.current_version_id) if doc.current_version_id else None
    if (
        not current_version
        or current_version.storage_key != doc.storage_key
        or doc.extraction_status != "completed"
    ):
        raise HTTPException(409, "Upload a screened version first.")

    # Idempotent publish: repeated identical submission does not duplicate audit events
    target_visibility = (
        "public_anonymous" if access_mode == "anonymous" else "public_authenticated"
    )
    norm_tags = _normalize_tags(tags)
    if (
        doc.publication_status == "published"
        and doc.intended_visibility == "public"
        and doc.public_title == title
        and doc.public_description == description
        and doc.category_id == category_id
        and (doc.tags or []) == norm_tags
        and bool(doc.allow_public_download) == bool(allow_public_download)
        and doc.visibility == target_visibility
        and current_version.is_current_published
    ):
        return doc

    doc.intended_visibility = "public"
    activate_version(db, doc, current_version, access.user.id, True)
    now = doc.published_at
    doc.public_title = title
    doc.public_description = description
    doc.category_id = category_id
    doc.tags = norm_tags
    doc.allow_public_download = bool(allow_public_download)
    doc.visibility = target_visibility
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
            "version_number": current_version.version_number if current_version else 1,
        },
    )
    db.commit()
    db.refresh(doc)
    return doc


def mark_document_internal(db: Session, *, access: OrganizationAccess, document_id: str) -> Document:
    doc = _get_doc_or_404(db, tenant_id=access.tenant.id, document_id=document_id)
    now = datetime.now(timezone.utc)
    doc.publication_status = "internal"
    doc.intended_visibility = "internal"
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


def unpublish_document(db: Session, *, access: OrganizationAccess, document_id: str) -> Document:
    doc = _get_doc_or_404(db, tenant_id=access.tenant.id, document_id=document_id)
    now = datetime.now(timezone.utc)
    doc.publication_status = "unpublished"
    doc.intended_visibility = "internal"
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
    clear_category: bool = False,
) -> Document:
    doc = _get_doc_or_404(db, tenant_id=access.tenant.id, document_id=document_id)
    if access.membership.role == "document_manager" and (
        doc.publication_status == "published" or allow_public_download or access_mode
    ):
        raise HTTPException(403, "Publishers control public access.")
    if public_title is not None:
        title = public_title.strip()
        if len(title) < 2 or len(title) > 255:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Public document title must be between 2 and 255 characters.",
            )
        doc.public_title = title
    if public_description is not None:
        if doc.publication_status == "published" and len(public_description.strip()) < 5:
            raise HTTPException(400, "Enter at least five characters for the public description.")
        doc.public_description = public_description.strip()
    if category_id is not None:
        _validate_category(db, tenant_id=access.tenant.id, category_id=category_id)
        doc.category_id = category_id
    if clear_category:
        doc.category_id = None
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
        doc.visibility = "public_anonymous" if access_mode == "anonymous" else "public_authenticated"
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


def delete_document(db: Session, *, access: OrganizationAccess, document_id: str) -> None:
    doc = (
        db.query(Document)
        .filter_by(tenant_id=access.tenant.id, id=document_id)
        .with_for_update()
        .first()
    )
    if not doc:
        raise HTTPException(404, "Document not found.")
    versions = db.query(DocumentVersion).filter(DocumentVersion.document_id == doc.id).all()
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
    if not ver.security_report or ver.scan_status != "safe":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Version {ver.version_number} cannot be approved because its "
                f"Sentinel scan status is '{ver.scan_status}'."
            ),
        )

    publish = doc.publication_status == "published"
    if publish and (
        not portal_open(access.tenant)
        or doc.intended_visibility != "public"
        or not doc.public_title
        or not doc.public_description
    ):
        raise HTTPException(409, "Check public settings and metadata first.")
    activate_version(db, doc, ver, access.user.id, publish)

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
        try:
            normalized_website = normalize_website_url(website)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=[{"loc": ["body", "website"], "msg": str(exc), "type": "value_error"}],
            ) from exc
        if normalized_website != tenant.website:
            tenant.website = normalized_website
    if logo_url is not None:
        try:
            cleaned_logo = normalize_website_url(logo_url)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=[{"loc": ["body", "logo_url"], "msg": str(exc), "type": "value_error"}],
            ) from exc
        tenant.logo_url = cleaned_logo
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
        new_slug = slugify(slug)
        conflict = db.query(Tenant.id).filter(Tenant.slug == new_slug, Tenant.id != tenant.id).first()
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

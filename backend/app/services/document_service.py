import threading
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import func, or_, text

from app.core.tenant import PERMISSIONS, apply_transaction_tenant_context
from app.db.models import Document, DocumentChunk, DocumentVersion, Membership, Tenant
from app.services.audit_service import record_audit_event
from app.services.publishing_service import (
    _normalize_tags,
    _validate_category,
    activate_version,
    portal_open,
)
from app.services.risk_engine import persist
from app.services.screening_service import MIME, screen, validate_upload
from app.services.storage_service import (
    compute_sha256,
    delete_storage_file,
    save_document_bytes,
)


def can_publish(access):
    return (
        access.membership is not None and "documents.publish" in PERMISSIONS[access.membership.role]
    )


def visible_documents(db, access):
    query = db.query(Document).filter(Document.tenant_id == access.tenant.id)
    return (
        query
        if access.membership.role in {"reviewer", "admin", "owner"}
        else query.filter(Document.origin == "member")
    )


def get_tenant_document(db, *, access, document_id):
    doc = visible_documents(db, access).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(404, "Document not found.")
    return doc


def list_tenant_documents(db, access, section, q, order, page, size, category_id=None):
    query = visible_documents(db, access).filter(Document.archived == (section == "archived"))
    if category_id is not None:
        query = query.filter(Document.category_id == category_id)
    if section == "external":
        query = query.filter(Document.origin == "external")
    elif section == "review":
        query = query.filter(Document.scan_status != "safe")
    elif section == "internal":
        # Strictly documents intended for internal use (never misclassified public drafts!)
        query = query.filter(
            Document.origin == "member",
            Document.intended_visibility == "internal",
            Document.publication_status != "published",
        )
    elif section == "drafts":
        query = query.filter(
            Document.origin == "member",
            Document.scan_status == "safe",
            Document.publication_status.in_(["draft", "awaiting_publication", "unpublished"]),
        )
    elif section == "published":
        query = query.filter(Document.publication_status == "published")
    if q:
        query = query.filter(
            or_(
                Document.filename.icontains(q, autoescape=True),
                Document.public_title.icontains(q, autoescape=True),
                Document.id.icontains(q, autoescape=True),
            )
        )
    sort = {
        "oldest": Document.created_at,
        "name": func.lower(func.coalesce(Document.public_title, Document.filename)),
        "size": Document.file_size_bytes.desc(),
    }.get(order, Document.created_at.desc())
    return (
        query.add_columns(DocumentVersion.version_number)
        .outerjoin(DocumentVersion, Document.current_version_id == DocumentVersion.id)
        .order_by(sort, Document.id)
        .offset((page - 1) * size)
        .limit(size + 1)
        .all()
    )


# Prevent duplicate local inference for the same idempotency key. PostgreSQL
# also serializes the commit across workers. Never wait while holding a DB lock.
_upload_locks = [threading.Lock() for _ in range(128)]


def process_document_upload(db, *, access, upload, request_id=None, **options):
    if request_id is None:
        return _process(db, access=access, upload=upload, **options)
    lock = _upload_locks[request_id.int % len(_upload_locks)]
    if not lock.acquire(blocking=False):
        db.rollback()
        lock.acquire()
    try:
        return _process(db, access=access, upload=upload, request_id=request_id, **options)
    finally:
        lock.release()


def _process(
    db,
    *,
    access,
    upload,
    intended_visibility="internal",
    public_title=None,
    public_description=None,
    category_id=None,
    tags=None,
    allow_public_download=False,
    require_visitor_login=False,
    request_id=None,
    document_id=None,
    change_notes=None,
):
    external = access.membership is None
    public = intended_visibility == "public"
    if intended_visibility not in ("internal", "public"):
        raise HTTPException(400, "Choose Internal or Public.")
    if public and not can_publish(access):
        raise HTTPException(403, "Only owners and admins can publish documents.")
    title, description = (public_title or "").strip(), (public_description or "").strip()
    if public and (not 2 <= len(title) <= 255 or not 5 <= len(description) <= 4000):
        raise HTTPException(
            400, "Enter a public title and a description of at least five characters."
        )
    tenant_id, user_id = access.tenant.id, access.user.id
    if (
        external
        and db.query(Membership.id)
        .filter_by(tenant_id=tenant_id, user_id=user_id, status="active")
        .first()
    ):
        raise HTTPException(403, "Use your workspace to upload files.")
    original = None
    if document_id:
        target = get_tenant_document(db, access=access, document_id=document_id)
        if target.archived or target.origin != "member":
            raise HTTPException(404, "Document not found.")
        if target.publication_status == "published" and not can_publish(access):
            raise HTTPException(403, "Only publishers can replace a published document.")
        original = target.updated_at
        public = target.intended_visibility == "public"
        if public:
            require_visitor_login = target.visibility == "public_authenticated"
            allow_public_download = target.allow_public_download
    name, ext, data, detected_mime = validate_upload(upload)
    checksum = compute_sha256(data)
    if request_id:
        prior = (
            db.query(DocumentVersion)
            .filter_by(tenant_id=tenant_id, uploaded_by_user_id=user_id, request_id=request_id)
            .first()
        )
        if prior and prior.processing_status in ("COMPLETE", "QUARANTINED", "REJECTED"):
            saved = db.get(Document, prior.document_id)
            if (
                not saved
                or saved.tenant_id != tenant_id
                or (saved.origin == "external") != external
                or prior.checksum_sha256 != checksum
                or (document_id and saved.id != document_id)
            ):
                raise HTTPException(409, "This upload identifier has already been used.")
            if (external and not portal_open(access.tenant)) or (
                not external
                and (
                    access.membership.status != "active"
                    or "documents.upload" not in PERMISSIONS[access.membership.role]
                )
            ):
                raise HTTPException(403, "Workspace access has changed.")
            return prior if document_id else saved
    # Release the database connection during CPU work. Revalidate access under
    # row locks afterwards, including suspension or role changes during OCR.
    db.rollback()
    report = {
        "purpose": "external" if external else ("public" if public else "internal"),
        "requested_download": allow_public_download,
        "requested_login": require_visitor_login,
    }
    pages = []
    result, chunks = screen(data, ext, (user_id, request_id), report, detected_mime=detected_mime, checksum=checksum, extracted_pages=pages)
    tenant = (
        db.query(Tenant).filter_by(id=tenant_id, status="active").with_for_update(read=True).first()
    )
    if not tenant or not access.user.is_active:
        raise HTTPException(403, "Workspace access has changed.")
    member = (
        db.query(Membership)
        .filter_by(tenant_id=tenant_id, user_id=user_id, status="active")
        .with_for_update(read=True)
        .first()
    )
    if document_id and member and "documents.update" not in PERMISSIONS[member.role]:
        raise HTTPException(403, "Workspace access has changed.")
    if external:
        if member or not portal_open(tenant):
            raise HTTPException(403, "Submissions are unavailable for this account.")
    elif (
        not member
        or "documents.upload" not in PERMISSIONS[member.role]
        or (public and "documents.publish" not in PERMISSIONS[member.role])
    ):
        raise HTTPException(403, "Workspace access has changed.")
    apply_transaction_tenant_context(
        db, tenant_id=tenant_id, organization_id=tenant.organization_id, user_id=user_id
    )
    _validate_category(db, tenant_id=tenant_id, category_id=category_id)
    retry_original = False
    if request_id:
        # Serialize even concurrent retries across application workers.
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": str(request_id)},
        )
        prior = (
            db.query(DocumentVersion)
            .filter_by(tenant_id=tenant_id, uploaded_by_user_id=user_id, request_id=request_id)
            .first()
        )
        if prior:
            saved = db.get(Document, prior.document_id)
            if (
                not saved
                or saved.tenant_id != tenant_id
                or prior.checksum_sha256 != checksum
                or (saved.origin == "external") != external
                or (document_id and document_id != saved.id)
            ):
                raise HTTPException(409, "This upload identifier has already been used.")
            if prior.scan_status != "failed" and prior.extraction_status == "completed":
                return prior if document_id else saved
            # A failed attempt can be retried in place, retaining history.
            prior.request_id = None
            db.flush()
            document_id, retry_original = saved.id, not document_id

    now = datetime.now(UTC)
    doc = None
    number = 1
    if document_id:
        doc = (
            db.query(Document)
            .filter_by(
                tenant_id=tenant_id,
                id=document_id,
                archived=False,
                origin="external" if external else "member",
            )
            .with_for_update()
            .first()
        )
        if not doc or (external and doc.uploaded_by_user_id != user_id):
            raise HTTPException(404, "Document not found.")
        if original and original != doc.updated_at:
            raise HTTPException(
                409, "This document changed during screening. Refresh before continuing."
            )
        if doc.publication_status == "published" and (not can_publish(access) or retry_original):
            raise HTTPException(403, "Only publishers can replace a published document.")
        number = (
            db.query(func.max(DocumentVersion.version_number))
            .filter_by(document_id=doc.id)
            .scalar()
            or 0
        )
        number += 1
        if retry_original and doc.current_version_id != prior.id:
            raise HTTPException(409, "This document has already been revised.")

    key = save_document_bytes(tenant_id=tenant_id, extension=ext, data=data)
    try:
        values = dict(
            **result,
            tenant_id=tenant_id,
            filename=name,
            content_type=MIME[ext],
            file_size_bytes=len(data),
            storage_key=key,
            uploaded_by_user_id=user_id,
        )
        if doc is None:
            doc = Document(
                **values,
                organization_id=tenant.organization_id,
                scanned_at=now,
                origin="external" if external else "member",
                review_status="received" if external else None,
                intended_visibility=intended_visibility,
                public_title=title or None,
                public_description=description or None,
                category_id=category_id,
                tags=_normalize_tags(tags),
                publication_status="draft",
                visibility="internal",
            )
            db.add(doc)
            db.flush()
        version = DocumentVersion(
            **values,
            document_id=doc.id,
            version_number=number,
            request_id=request_id,
            checksum_sha256=checksum,
            change_notes=change_notes or ("Initial upload" if number == 1 else None),
        )
        prior_match = db.query(DocumentVersion).filter_by(
            tenant_id=tenant_id, checksum_sha256=checksum
        )
        if prior_match.filter_by(document_id=doc.id).first():
            report["duplicate"] = "UNCHANGED"
        elif prior_match.first():
            report["duplicate"] = "ORGANIZATION"
        persist(version, report)
        db.add(version)
        db.flush()
        db.refresh(version)
        if version.scan_status == "safe" and version.extraction_status == "completed" and chunks:
            if not external:
                db.add_all(
                    DocumentChunk(
                        document_id=doc.id,
                        version_id=version.id,
                        tenant_id=tenant_id,
                        chunk_index=c["chunk_index"],
                        page_number=c.get("page"),
                        content=c["text"],
                    )
                    for c in chunks
                )
            publish = (
                can_publish(access)
                and doc.origin == "member"
                and doc.intended_visibility == "public"
                and portal_open(tenant)
                and (
                    doc.publication_status == "published"
                    or ((not document_id or retry_original) and public)
                )
                and bool(doc.public_title and doc.public_description)
            )
            if (
                publish
                or doc.publication_status != "published"
                and (not document_id or retry_original or can_publish(access))
            ):
                activate_version(db, doc, version, user_id, publish)
                if publish and (not document_id or retry_original):
                    doc.visibility = (
                        "public_authenticated" if require_visitor_login else "public_anonymous"
                    )
                    doc.allow_public_download = allow_public_download
                elif not publish and doc.intended_visibility == "internal" and not external:
                    doc.publication_status = "internal"
        elif not document_id or retry_original:
            activate_version(db, doc, version, user_id, False)
        if not external and pages and version.is_current_published and doc.current_version_id == version.id:
            from app.services.ai.index import stage
            stage(db, pages, checksum, document_id=doc.id)
        for action in (
            (["malware_incident"] if version.security_decision == "QUARANTINE" else [])
            + ["version_uploaded" if document_id else "uploaded", "scanned"]
            + (["auto_published"] if version.is_current_published else [])
        ):
            record_audit_event(
                db,
                tenant_id=tenant_id,
                actor_user_id=user_id,
                action="document." + action,
                entity_type="document",
                entity_id=doc.id,
                details={
                    "decision": version.security_decision,
                    "version_number": number,
                    "scan_status": version.scan_status,
                    "model_version": version.model_version,
                },
            )
        db.commit()
    except Exception:
        db.rollback()
        delete_storage_file(key)
        raise
    return version if document_id and not retry_original else doc


def store_rescan(db, version, report, result, chunks, origin):
    """Refresh derived search data and version status in one transaction."""
    persist(version, report)
    for field, value in result.items():
        setattr(version, field, value)
    db.query(DocumentChunk).filter_by(
        tenant_id=version.tenant_id, version_id=version.id
    ).delete(synchronize_session=False)
    if version.scan_status == "safe" and origin == "member":
        db.add_all(
            DocumentChunk(
                document_id=version.document_id,
                version_id=version.id,
                tenant_id=version.tenant_id,
                chunk_index=c["chunk_index"],
                page_number=c.get("page"),
                content=c["text"],
            )
            for c in chunks
        )

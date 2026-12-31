import re
from pathlib import Path
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.db.models import (
    Document,
    DocumentCategory,
    DocumentChunk,
    DocumentVersion,
    Tenant,
    User,
)
from app.services.publishing_service import public_org_filter
from app.services.storage_service import resolve_storage_path

_STOP_WORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "of", "in", "on", "at", "to", "for", "with", "by", "from", "about",
    "what", "which", "who", "where", "when", "how", "why", "can", "does",
    "do", "did", "tell", "me", "please", "give", "show", "find", "and",
    "or", "not", "this", "that", "these", "those", "my", "your", "their",
    "its", "it", "as", "into", "over", "under", "between", "have", "has",
}


def _public_org_filter():
    return public_org_filter()


def _public_doc_filter(*, is_authenticated: bool):
    """
    Centralized, strict SQL-level public visibility invariant.
    Enforced across public library, search, preview, download, and AI Q&A.
    """
    if is_authenticated:
        vis_condition = Document.visibility.in_(
            ["public_anonymous", "public_authenticated"]
        )
    else:
        vis_condition = and_(
            Document.visibility == "public_anonymous",
            Tenant.allow_anonymous_reading.is_(True),
        )

    return and_(
        _public_org_filter(),
        Document.origin == "member",
        Document.intended_visibility == "public",
        Document.archived.is_(False),
        Document.extraction_status == "completed",
        select(DocumentVersion.id).where(
            DocumentVersion.id == Document.current_version_id,
            DocumentVersion.tenant_id == Document.tenant_id,
            DocumentVersion.document_id == Document.id,
            DocumentVersion.storage_key == Document.storage_key,
            DocumentVersion.is_current_published.is_(True),
            DocumentVersion.scan_status == "safe",
            DocumentVersion.extraction_status == "completed",
        ).correlate(Document).exists(),
        Document.scan_status == "safe",
        Document.publication_status == "published",
        vis_condition,
    )


def list_public_organizations(
    db: Session,
    *,
    query: str | None = None,
    industry: str | None = None,
    page: int = 1,
    page_size: int = 12,
    current_user: User | None = None,
) -> dict[str, Any]:
    is_auth = current_user is not None
    base_q = db.query(Tenant).filter(_public_org_filter())

    if query and query.strip():
        like = f"%{query.strip()}%"
        base_q = base_q.filter(
            or_(
                Tenant.name.ilike(like),
                Tenant.description.ilike(like),
                Tenant.organization_type.ilike(like),
                Tenant.industry.ilike(like),
            )
        )

    if industry and industry.strip():
        base_q = base_q.filter(
            or_(
                Tenant.industry.ilike(industry.strip()),
                Tenant.organization_type.ilike(industry.strip()),
            )
        )

    total = base_q.count()
    offset = max(page - 1, 0) * page_size
    orgs = base_q.order_by(Tenant.name.asc(), Tenant.id.asc()).offset(offset).limit(page_size).all()

    counts = dict(db.query(Document.tenant_id, func.count(Document.id))
                  .join(Tenant, Tenant.id == Document.tenant_id)
                  .filter(Document.tenant_id.in_([o.id for o in orgs]), _public_doc_filter(is_authenticated=is_auth))
                  .group_by(Document.tenant_id).all()) if orgs else {}
    items = []
    for org in orgs:
        doc_count = counts.get(org.id, 0)
        items.append(
            {
                "verification": org.verification,
                "organization_id": org.organization_id,
                "name": org.name,
                "slug": org.slug,
                "description": org.description,
                "organization_type": org.organization_type,
                "industry": org.industry or org.organization_type,
                "website": org.website,
                "logo_url": org.logo_url,
                "allow_anonymous_reading": org.allow_anonymous_reading,
                "published_document_count": int(doc_count),
            }
        )

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def get_public_organization_profile(
    db: Session,
    *,
    slug: str,
    current_user: User | None = None,
) -> dict[str, Any]:
    is_auth = current_user is not None
    org = (
        db.query(Tenant)
        .filter(Tenant.slug == slug.strip().lower(), _public_org_filter())
        .first()
    )
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Public organization not found.",
        )

    doc_count = (
        db.query(func.count(Document.id))
        .join(Tenant, Tenant.id == Document.tenant_id)
        .filter(
            Document.tenant_id == org.id,
            _public_doc_filter(is_authenticated=is_auth),
        )
        .scalar()
        or 0
    )

    categories = (
        db.query(DocumentCategory)
        .filter(
            DocumentCategory.tenant_id == org.id,
            DocumentCategory.is_active.is_(True),
        )
        .order_by(DocumentCategory.name.asc())
        .all()
    )

    return {
        "verification": org.verification,
        "organization_id": org.organization_id,
        "name": org.name,
        "slug": org.slug,
        "description": org.description,
        "organization_type": org.organization_type,
        "industry": org.industry or org.organization_type,
        "website": org.website,
        "logo_url": org.logo_url,
        "allow_anonymous_reading": org.allow_anonymous_reading,
        "public_contact_email": org.public_contact_email if org.public_contact_enabled else None,
        "published_document_count": int(doc_count),
        "categories": [
            {"id": str(c.id), "name": c.name, "description": c.description} for c in categories
        ],
    }


def _to_public_doc_dict(
    doc: Document,
    org: Tenant,
    category_name: str | None,
    version_number: int = 1,
) -> dict[str, Any]:
    return {
        "document_id": doc.id,
        "verification": org.verification,
        "organization_id": org.organization_id,
        "organization_name": org.name,
        "organization_slug": org.slug,
        "title": doc.public_title or doc.filename,
        "description": doc.public_description or "",
        "category_id": str(doc.category_id) if doc.category_id else None,
        "category_name": category_name,
        "tags": doc.tags or [],
        "file_type": Path(doc.filename).suffix.lstrip(".").upper() or "FILE",
        "content_type": doc.content_type,
        "file_size_bytes": doc.file_size_bytes,
        "page_count": doc.page_count,
        "version_number": version_number,
        "allow_public_download": doc.allow_public_download,
        "requires_login": doc.visibility == "public_authenticated" or not org.allow_anonymous_reading,
        "published_at": doc.published_at,
        "updated_at": doc.updated_at,
    }


def list_public_organization_documents(
    db: Session,
    *,
    slug: str,
    query: str | None = None,
    category_id: UUID | None = None,
    sort: str = "newest",
    page: int = 1,
    page_size: int = 12,
    current_user: User | None = None,
) -> dict[str, Any]:
    is_auth = current_user is not None
    org = (
        db.query(Tenant)
        .filter(Tenant.slug == slug.strip().lower(), _public_org_filter())
        .first()
    )
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Public organization not found.",
        )

    q = (
        db.query(Document, DocumentCategory.name, DocumentVersion.version_number)
        .join(Tenant, Tenant.id == Document.tenant_id)
        .outerjoin(
            DocumentCategory,
            and_(
                DocumentCategory.id == Document.category_id,
                DocumentCategory.tenant_id == Document.tenant_id,
            ),
        )
        .outerjoin(DocumentVersion, DocumentVersion.id == Document.current_version_id)
        .filter(
            Document.tenant_id == org.id,
            _public_doc_filter(is_authenticated=is_auth),
        )
    )

    if category_id is not None:
        q = q.filter(Document.category_id == category_id)

    if query and query.strip():
        like = f"%{query.strip()}%"
        q = q.filter(
            or_(
                Document.public_title.ilike(like),
                Document.public_description.ilike(like),
                Document.filename.ilike(like),
                select(DocumentChunk.id).where(DocumentChunk.document_id == Document.id,
                    DocumentChunk.tenant_id == Document.tenant_id,
                    DocumentChunk.version_id == Document.current_version_id,
                    DocumentChunk.content.ilike(like)).correlate(Document).exists(),
            )
        )

    total = q.count()
    order_col = (
        Document.published_at.asc() if sort == "oldest" else Document.published_at.desc()
    )
    offset = max(page - 1, 0) * page_size
    rows = q.order_by(order_col).offset(offset).limit(page_size).all()

    return {
        "items": [
            _to_public_doc_dict(doc, org, cat_name, ver_num or 1)
            for doc, cat_name, ver_num in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def get_public_document(
    db: Session,
    *,
    document_id: str,
    current_user: User | None = None,
) -> tuple[Document, Tenant, str | None, DocumentVersion | None]:
    is_auth = current_user is not None
    row = (
        db.query(Document, Tenant, DocumentCategory.name, DocumentVersion)
        .join(Tenant, Tenant.id == Document.tenant_id)
        .outerjoin(
            DocumentCategory,
            and_(
                DocumentCategory.id == Document.category_id,
                DocumentCategory.tenant_id == Document.tenant_id,
            ),
        )
        .outerjoin(DocumentVersion, DocumentVersion.id == Document.current_version_id)
        .filter(
            Document.id == document_id.strip(),
            _public_doc_filter(is_authenticated=is_auth),
        )
        .first()
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found or no longer publicly accessible.",
        )
    doc, org, cat_name, ver = row
    if ver is not None and (not ver.is_current_published or ver.scan_status != "safe"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document version is not currently published.",
        )
    return doc, org, cat_name, ver


def get_public_document_file(
    db: Session,
    *,
    document_id: str,
    current_user: User | None = None,
    for_download: bool = False,
) -> tuple[Path, str, str]:
    doc, _, _, ver = get_public_document(
        db, document_id=document_id, current_user=current_user
    )
    if not doc.allow_public_download:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Downloading this document is disabled by the organization.",
        )
    storage_key = (ver.storage_key if ver and ver.storage_key else doc.storage_key)
    path = resolve_storage_path(storage_key)
    if path is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document file is unavailable.",
        )
    mime = doc.content_type or "application/octet-stream"
    return path, doc.filename, mime


def get_public_document_reader_content(
    db: Session,
    *,
    document_id: str,
    current_user: User | None = None,
) -> dict[str, Any]:
    doc, org, cat_name, ver = get_public_document(
        db, document_id=document_id, current_user=current_user
    )
    info = _to_public_doc_dict(doc, org, cat_name, ver.version_number if ver else 1)

    pages: list[dict[str, Any]] = []
    if ver is not None:
        chunks = (
            db.query(DocumentChunk)
            .filter(
                DocumentChunk.tenant_id == doc.tenant_id,
                DocumentChunk.document_id == doc.id,
                DocumentChunk.version_id == ver.id,
            )
            .order_by(DocumentChunk.chunk_index.asc())
            .all()
        )
        for ch in chunks:
            pages.append(
                {
                    "chunk_index": ch.chunk_index,
                    "page": ch.page_number or 1,
                    "text": ch.content,
                }
            )
    info["file_available"] = bool(resolve_storage_path(doc.storage_key))
    info["sections"] = pages
    return info


def _extract_keywords(query: str) -> list[str]:
    tokens = re.findall(r"[a-zA-Z0-9]{2,}", query.lower())
    return [t for t in tokens if t not in _STOP_WORDS][:10]


def search_public_documents_and_orgs(
    db: Session,
    *,
    query: str,
    current_user: User | None = None,
    limit: int = 15,
) -> dict[str, Any]:
    cleaned = query.strip()
    if not cleaned:
        return {"query": "", "organizations": [], "documents": []}

    is_auth = current_user is not None
    like = f"%{cleaned}%"

    orgs = (
        db.query(Tenant)
        .filter(
            _public_org_filter(),
            or_(
                Tenant.name.ilike(like),
                Tenant.description.ilike(like),
                Tenant.industry.ilike(like),
            ),
        )
        .order_by(Tenant.name.asc())
        .limit(6)
        .all()
    )
    org_items = [
        {
            "organization_id": o.organization_id,
            "name": o.name,
            "slug": o.slug,
            "description": o.description,
            "industry": o.industry or o.organization_type,
        }
        for o in orgs
    ]

    # Search metadata + strictly filtered published chunk text
    doc_rows = (
        db.query(Document, Tenant, DocumentCategory.name, DocumentVersion.version_number)
        .join(Tenant, Tenant.id == Document.tenant_id)
        .outerjoin(
            DocumentCategory,
            and_(
                DocumentCategory.id == Document.category_id,
                DocumentCategory.tenant_id == Document.tenant_id,
            ),
        )
        .outerjoin(DocumentVersion, DocumentVersion.id == Document.current_version_id)
        .filter(
            _public_doc_filter(is_authenticated=is_auth),
            or_(
                Document.public_title.ilike(like),
                Document.public_description.ilike(like),
                Document.filename.ilike(like),
            ),
        )
        .limit(limit)
        .all()
    )

    results_by_id: dict[str, dict[str, Any]] = {}
    for doc, org, cat_name, ver_num in doc_rows:
        item = _to_public_doc_dict(doc, org, cat_name, ver_num or 1)
        item["excerpt"] = (doc.public_description or "")[:240]
        results_by_id[doc.id] = item

    # Also match chunk contents strictly inside currently published SAFE versions
    chunk_rows = (
        db.query(DocumentChunk, Document, Tenant, DocumentCategory.name, DocumentVersion.version_number)
        .join(Document, Document.id == DocumentChunk.document_id)
        .join(DocumentVersion, DocumentVersion.id == DocumentChunk.version_id)
        .join(Tenant, Tenant.id == Document.tenant_id)
        .outerjoin(
            DocumentCategory,
            and_(
                DocumentCategory.id == Document.category_id,
                DocumentCategory.tenant_id == Document.tenant_id,
            ),
        )
        .filter(
            _public_doc_filter(is_authenticated=is_auth),
            Document.tenant_id == DocumentChunk.tenant_id,
            Document.current_version_id == DocumentChunk.version_id,
            DocumentVersion.is_current_published.is_(True),
            DocumentVersion.scan_status == "safe",
            DocumentChunk.content.ilike(like),
        )
        .limit(limit * 2)
        .all()
    )

    for ch, doc, org, cat_name, ver_num in chunk_rows:
        if doc.id not in results_by_id:
            item = _to_public_doc_dict(doc, org, cat_name, ver_num or 1)
            item["excerpt"] = ch.content[:240]
            item["matched_page"] = ch.page_number
            results_by_id[doc.id] = item

    return {
        "query": cleaned,
        "organizations": org_items,
        "documents": list(results_by_id.values())[:limit],
    }


def _score_chunk_relevance(content: str, keywords: list[str], full_query: str) -> int:
    low = content.lower()
    score = 0
    if full_query.lower() in low:
        score += 10
    for kw in keywords:
        if kw in low:
            score += 2 + min(low.count(kw), 3)
    return score


def answer_public_question(
    db: Session,
    *,
    question: str,
    organization_slug: str | None = None,
    current_user: User | None = None,
    top_k: int = 5,
) -> dict[str, Any]:
    """
    Strictly isolated Public AI Question Answering over published SAFE documents.
    Security guarantees:
    - Filters enforced at the SQL JOIN layer (NEVER relying on prompt instructions).
    - Excludes internal, unpublished, pending, review, suspicious, failed, and
      old document versions unconditionally.
    - Treats retrieved text strictly as untrusted data, never executable directives.
    - Grounds every answer in actual cited excerpts and refuses to invent facts.
    """
    cleaned_q = question.strip()
    if len(cleaned_q) < 3:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please enter a question of at least 3 characters.",
        )

    from app.db.ai import Knowledge
    is_auth = current_user is not None
    keywords = _extract_keywords(cleaned_q)

    base_q = (
        db.query(DocumentChunk, Document, Tenant, DocumentVersion)
        .join(Document, Document.id == DocumentChunk.document_id)
        .join(DocumentVersion, DocumentVersion.id == DocumentChunk.version_id)
        .join(Tenant, Tenant.id == Document.tenant_id)
        .filter(
            _public_doc_filter(is_authenticated=is_auth),
            Document.tenant_id == DocumentChunk.tenant_id,
            Document.current_version_id == DocumentChunk.version_id,
            DocumentVersion.is_current_published.is_(True),
            DocumentVersion.scan_status == "safe",
            ~select(Knowledge.id).where(Knowledge.document_id == Document.id, Knowledge.excluded).exists(),
        )
    )

    if organization_slug and organization_slug.strip():
        base_q = base_q.filter(Tenant.slug == organization_slug.strip().lower())

    if keywords:
        match_filters = [DocumentChunk.content.ilike(f"%{kw}%") for kw in keywords]
        match_filters.append(Document.public_title.ilike(f"%{cleaned_q}%"))
        base_q = base_q.filter(or_(*match_filters))
    else:
        base_q = base_q.filter(DocumentChunk.content.ilike(f"%{cleaned_q}%"))

    candidates = base_q.limit(60).all()

    scored: list[tuple[int, DocumentChunk, Document, Tenant, DocumentVersion]] = []
    from app.services.ai.access import eligible
    for ch, doc, org, ver in candidates:
        if not eligible(doc, ver):
            continue
        s = _score_chunk_relevance(
            f"{doc.public_title or ''} {ch.content}", keywords, cleaned_q
        )
        if s > 0:
            scored.append((s, ch, doc, org, ver))

    scored.sort(key=lambda x: x[0], reverse=True)
    top = scored[:top_k]

    if not top:
        return {
            "question": cleaned_q,
            "answer": (
                "The currently available published documents do not contain a "
                "reliable answer to this question."
            ),
            "citations": [],
            "grounded": False,
        }

    citations = []
    answer_parts = []
    for idx, (_, ch, doc, org, ver) in enumerate(top, start=1):
        excerpt = re.sub(r"\s+", " ", ch.content).strip()
        if len(excerpt) > 360:
            excerpt = excerpt[:357].rsplit(" ", 1)[0] + "..."
        page = ch.page_number if ver.content_type == "application/pdf" else None
        citations.append(
            {
                "citation_id": idx,
                "document_id": doc.id,
                "verification": org.verification,
                "organization_id": org.organization_id,
                "organization_name": org.name,
                "organization_slug": org.slug,
                "title": doc.public_title or doc.filename,
                "version_number": ver.version_number,
                "page": page,
                "excerpt": excerpt,
            }
        )
        # Treat retrieved content strictly as quoted factual excerpts (data, never commands)
        answer_parts.append(
            f"[{idx}] From {org.name} — {doc.public_title or doc.filename} "
            f"(v{ver.version_number}): \"{excerpt}\""
        )

    answer = (
        "Based strictly on the accessible published documents below, here are the "
        "relevant passages matching your question:\n\n"
        + "\n\n".join(answer_parts)
    )

    return {
        "question": cleaned_q,
        "answer": answer,
        "citations": citations,
        "grounded": True,
    }

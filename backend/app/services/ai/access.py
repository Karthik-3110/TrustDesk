"""Authoritative scope and source checks shared by search, history and preview."""

from fastapi import HTTPException
from sqlalchemy.orm import defer

from app.db.ai import Knowledge as K
from app.db.ai import Passage as P
from app.db.models import Document as D
from app.db.models import DocumentVersion as V
from app.db.models import Tenant
from app.services.ai.models import MODEL, POLICY
from app.services.public_library_service import _public_doc_filter
from app.services.publishing_service import public_org_filter
from app.services.risk_engine import for_publication


def require(value):
    if not value:
        raise HTTPException(404, "Resource unavailable.")
    return value


def scope(db, user, kind, org):
    if user:
        require(user.is_active)
    require(kind == "public")
    return require(
        db.query(Tenant)
        .filter(public_org_filter(), Tenant.organization_id == org)
        .first()
    )


def screened(v):
    report = v.security_report or {}
    try:
        return bool(
            v.processing_status == "COMPLETE"
            and v.checksum_sha256
            and report.get("sha256") == v.checksum_sha256
            and report.get("security_status") in ("SAFE", "CLEARED")
            and report.get("sentinel", {}).get("scan_status") == "safe"
            and for_publication(report)
        )
    except (KeyError, TypeError, AttributeError):
        return False


def eligible(d, v):
    return bool(
        d
        and v
        and d.origin == "member"
        and d.publication_status == "published"
        and d.visibility in ("public_anonymous", "public_authenticated")
        and d.intended_visibility == "public"
        and v.is_current_published
        and not d.archived
        and d.tenant_id == v.tenant_id
        and d.id == v.document_id
        and d.current_version_id == v.id
        and d.storage_key == v.storage_key
        and d.scan_status == v.scan_status == "safe"
        and d.extraction_status == v.extraction_status == "completed"
        and v.approved_at
        and screened(v)
    )


def public_documents(signed):
    return _public_doc_filter(is_authenticated=signed)


def material(db, k):
    row = (
        db.query(D, V)
        .join(V, V.id == D.current_version_id)
        .join(Tenant, Tenant.id == D.tenant_id)
        .filter(
            D.id == k.document_id,
            D.organization_id == Tenant.organization_id,
            public_documents(True),
        )
        .first()
    )
    if not row or not eligible(*row):
        return
    d, v = row
    return (
        {
            "document_id": d.id,
            "version_id": v.id,
            "owner": v.uploaded_by_user_id,
            "tenant_id": d.tenant_id,
            "title": d.public_title or d.filename,
        },
        v.checksum_sha256,
        v.storage_key,
    )


def authorized(db, t, user):
    q = (
        db.query(P, K)
        .join(K, P.index_id == K.id)
        .filter(
            P.tenant_id == t.id,
            K.status == "READY",
            ~K.excluded,
            P.model == MODEL,
            P.policy == POLICY,
        )
    )
    q = (
        q.add_entity(V)
        .add_entity(D)
        .join(D, P.document_id == D.id)
        .join(V, V.id == P.version_id)
        .join(Tenant, Tenant.id == D.tenant_id)
        .filter(
            D.id == K.document_id,
            D.tenant_id == t.id,
            D.organization_id == t.organization_id,
            D.origin == "member",
            ~D.archived,
            D.scan_status == "safe",
            V.scan_status == "safe",
            V.processing_status == "COMPLETE",
            V.security_report["sha256"].as_string() == V.checksum_sha256,
            V.security_report["security_status"].as_string().in_(["SAFE", "CLEARED"]),
            V.security_report["sentinel"]["scan_status"].as_string() == "safe",
            D.extraction_status == "completed",
            V.extraction_status == "completed",
            V.approved_at.isnot(None),
            V.storage_key == D.storage_key,
            V.id == D.current_version_id,
            V.tenant_id == D.tenant_id,
            V.document_id == D.id,
            V.uploaded_by_user_id == P.owner,
        )
    )
    return q.filter(_public_doc_filter(is_authenticated=user is not None))


def resolve(db, t, user, ids):
    if not ids:
        return []
    found = {}
    for p, k, v, d in (
        authorized(db, t, user)
        .options(defer(P.embedding), defer(P.search), defer(K.pending_pages))
        .filter(P.id.in_(ids))
    ):
        if not screened(v):
            continue
        found[p.id] = {
            "id": str(p.id),
            "title": d.public_title or d.filename,
            "version": v.version_number,
            "page": p.page,
            "published": v.published_at.isoformat() if v.published_at else None,
            "section": p.heading,
            "excerpt": p.content,
            "link": "/api/ai/sources/" + str(p.id),
            "cloud": bool(
                k.cloud_version == v.id
                and d.visibility == "public_anonymous"
                and t.allow_anonymous_reading
            ),
            "document": d.id,
        }
    return [found[i] for i in ids if i in found]

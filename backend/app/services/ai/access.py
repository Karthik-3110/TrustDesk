"""Authoritative scope and source checks shared by search, history and preview."""

from fastapi import HTTPException

from app.api import exchange
from app.core.tenant import require_organization_membership
from app.db.ai import Knowledge as K
from app.db.ai import Passage as P
from app.db.models import Attachment as A
from app.db.models import Document as D
from app.db.models import DocumentRequest, Submission, Tenant, User
from app.db.models import DocumentVersion as V
from app.services.ai.models import MODEL, POLICY
from app.services.document_service import visible_documents
from app.services.public_library_service import _public_doc_filter
from app.services.publishing_service import public_org_filter
from app.services.risk_engine import for_publication


def require(value):
    if not value:
        raise HTTPException(404, "Resource unavailable.")
    return value


def scope(db, request, user, kind, org, sid):
    if user:
        require(user.is_active)
    if kind == "personal":
        r, s = exchange.applicant(db, require(user), require(sid))
        t = require(db.get(Tenant, r.tenant_id))
        require(t.organization_id == org)
        return t, (r, s)
    require(sid is None)
    if kind == "internal":
        access = require_organization_membership(org, request, require(user), db)
        return access.tenant, access
    require(kind == "public")
    return require(
        db.query(Tenant)
        .filter(public_org_filter(), Tenant.organization_id == org)
        .first()
    ), None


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


def material(db, k):
    if k.document_id:
        d = db.get(D, k.document_id)
        v = db.get(V, d.current_version_id) if d and d.current_version_id else None
        if not eligible(d, v):
            return
        meta = {
            "document_id": d.id,
            "version_id": v.id,
            "owner": v.uploaded_by_user_id,
            "tenant_id": d.tenant_id,
            "title": d.public_title or d.filename,
        }
    else:
        v = db.get(A, k.attachment_id)
        if not v or not v.current or not screened(v) or not exchange.cleared(v):
            return
        s = db.get(Submission, v.submission_id)
        r = db.get(DocumentRequest, s.request_id)
        meta = {
            "application_id": s.id,
            "attachment_id": v.id,
            "owner": s.applicant,
            "tenant_id": r.tenant_id,
            "title": v.filename,
        }
    t = db.get(Tenant, meta["tenant_id"])
    if (
        t
        and t.status == "active"
        and db.get(User, meta["owner"])
        and (not k.document_id or d.organization_id == t.organization_id)
    ):
        return meta, v.checksum_sha256, v.storage_key


def authorized(db, t, context, user, personal=False):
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
    if personal:
        _, s = require(context)
        return (
            q.add_entity(A)
            .join(A, P.attachment_id == A.id)
            .filter(
                A.id == K.attachment_id,
                A.current,
                A.submission_id == s.id,
                P.application_id == s.id,
                P.owner == user.id,
                A.security.in_(exchange.CLEAR),
            )
        )
    q = (
        q.add_entity(V)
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
    if context and not isinstance(context, tuple):
        return q.filter(
            D.id.in_(visible_documents(db, context).with_entities(D.id).statement)
        )
    return q.filter(_public_doc_filter(is_authenticated=user is not None))


def resolve(db, t, context, user, ids):
    if not ids:
        return []
    found = {}
    # Query the same anonymous policy once for the candidate set.
    public = set(
        db.scalars(
            db.query(P.id)
            .join(D, P.document_id == D.id)
            .join(Tenant, Tenant.id == D.tenant_id)
            .filter(
                P.id.in_(ids),
                D.tenant_id == t.id,
                P.version_id == D.current_version_id,
                _public_doc_filter(is_authenticated=False),
            )
            .statement
        )
    )
    for personal in [False, True] if isinstance(context, tuple) else [False]:
        for p, k, v in authorized(db, t, context, user, personal).filter(P.id.in_(ids)):
            if not screened(v) or (personal and not exchange.cleared(v)):
                continue
            d = None if personal else db.get(D, p.document_id)
            cloud = bool(d and k.cloud_version == v.id and p.id in public)
            found[p.id] = {
                "id": str(p.id),
                "title": (d.public_title or d.filename) if d else v.filename,
                "version": v.version_number if d else v.version,
                "page": p.page,
                "published": v.published_at.isoformat()
                if d and v.published_at
                else None,
                "section": p.heading,
                "excerpt": p.content,
                "link": "/api/ai/sources/" + str(p.id),
                "cloud": cloud,
                "document": d.id if d else f"file-{v.id}",
            }
    return [found[i] for i in ids if i in found]

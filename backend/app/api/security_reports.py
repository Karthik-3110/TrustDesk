"""Tenant-filtered version statistics and aggregate-only platform monitoring."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import Integer, String, cast, func, literal, or_, select, union_all
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.superadmin import require_superadmin
from app.core.tenant import PERMISSIONS, OrganizationAccess, permitted
from app.db.database import get_db
from app.db.models import (
    Attachment,
    Document,
    DocumentRequest,
    DocumentVersion,
    Evidence,
    Submission,
)
from app.services import malware, privacy
from app.services.document_classifier import classifier
from app.services.sentinel_service import sentinel_service
from app.services.sentinel_v2_service import sentinel_v2_service

router = APIRouter(prefix="/api", tags=["Sentinel"])


def rows(access=None):
    def fields(model):
        report = model.security_report
        return [
            model.security_decision.label("decision"),
            model.classification_status.label("match"),
            model.processing_status.label("state"),
            model.screened_at.label("at"),
            report["classification"]["final_detected_type"].astext.label("category"),
            report["privacy"]["status"].astext.label("privacy"),
            report["duplicate"].astext.label("duplicate"),
            cast(report["duration_ms"].astext, Integer).label("ms"),
            report["security_status"].astext.label("security"),
            report["sentinel"]["scan_status"].astext.label("prompt"),
        ]

    if not access:
        return union_all(
            *(select(*fields(m)) for m in (DocumentVersion, Attachment, Evidence))
        ).subquery()
    role = PERMISSIONS[access.membership.role]
    v = DocumentVersion
    d = (
        select(
            *fields(v),
            v.filename.label("name"),
            v.document_id.label("id"),
            cast(v.id, String).label("version_id"),
            v.version_number.label("version"),
            Document.origin.label("source"),
            literal(None, Integer).label("submission"),
            v.security_report.label("report"),
            v.file_size_bytes.label("size"),
            v.uploaded_at.label("created"),
        )
        .join(Document, Document.id == v.document_id)
        .where(
            v.tenant_id == access.tenant.id,
            Document.tenant_id == access.tenant.id,
            Document.archived.is_(False),
        )
    )
    if "submissions.read" not in role:
        return d.where(Document.origin == "member").subquery()
    a = Attachment
    files = (
        select(
            *fields(a),
            a.filename,
            cast(a.id, String),
            cast(a.id, String),
            a.version,
            literal("submission"),
            a.submission_id,
            a.security_report,
            a.size,
            a.created_at,
        )
        .join(Submission, Submission.id == a.submission_id)
        .join(DocumentRequest, DocumentRequest.id == Submission.request_id)
        .where(
            DocumentRequest.tenant_id == access.tenant.id,
            Submission.applicant != access.user.id,
            a.locked,
            Submission.submitted.is_not(None),
        )
    )
    return union_all(d, files).subquery()


def metrics(db, c):
    count = func.count()
    return dict(
        db.execute(
            select(
                count.filter(c.at.is_not(None)).label("screened"),
                count.filter(c.at.is_(None)).label("unscanned"),
                count.filter(c.security == "CLEARED").label("cleared"),
                count.filter(
                    c.decision.in_(
                        [
                            "MANUAL_SECURITY_REVIEW",
                            "RESTRICTED_SECURITY_REVIEW",
                            "PRIVACY_REVIEW",
                            "BUSINESS_REVIEW",
                            "CLASSIFICATION_REVIEW",
                        ]
                    )
                ).label("review"),
                count.filter(c.prompt == "suspicious").label("suspicious"),
                count.filter(c.decision == "QUARANTINE").label("malware"),
                count.filter(c["match"] == "MISMATCH").label("mismatches"),
                count.filter(c.privacy.in_(["SENSITIVE", "REVIEW"])).label("privacy"),
                count.filter(c.duplicate != "NONE").label("duplicates"),
                count.filter(c.state == "FAILED").label("failed"),
                count.filter(c.state == "PENDING").label("pending"),
                func.round(func.avg(c.ms)).label("average_ms"),
            )
        )
        .mappings()
        .one()
    )


@router.get("/organizations/{organization_id}/security/overview")
def overview(
    access: Annotated[OrganizationAccess, Depends(permitted("sentinel.read"))],
    db: Annotated[Session, Depends(get_db)],
    page: int = Query(1, ge=1, le=100000),
    q: str = Query("", max_length=120),
    status: str = "",
    source: str = "",
    match: str = "",
    incidents: bool = False,
):
    c = rows(access).c

    def chart(expr, condition=True):
        return dict(
            db.execute(
                select(expr, func.count())
                .where(condition, expr.is_not(None))
                .group_by(expr)
                .order_by(expr.desc())
                .limit(14)
            ).all()
        )

    stats = metrics(db, c)
    charts = {
        "decisions": chart(c.decision),
        "types": chart(c.category),
        "activity": chart(func.to_char(c.at, "YYYY-MM-DD")),
        "mismatches": chart(c.category, c["match"] == "MISMATCH"),
    }
    query = select(*c)
    if q:
        query = query.where(or_(c.name.icontains(q, autoescape=True), c.id == q))
    if status:
        query = query.where(c.decision == status)
    if source:
        query = query.where(c.source == source)
    if match:
        query = query.where(c["match"] == match)
    if incidents:
        query = query.where(c.decision.in_(["QUARANTINE", "RESTRICTED_SECURITY_REVIEW"]))
    items = (
        db.execute(
            query.order_by(c.at.desc().nullslast(), c.source, c.version_id)
            .limit(13)
            .offset((page - 1) * 12)
        )
        .mappings()
        .all()
    )
    return {
        "metrics": stats,
        "charts": charts,
        "items": [dict(x) for x in items[:12]],
        "more": len(items) > 12,
    }


@router.get("/superadmin/security/health", dependencies=[Depends(require_superadmin)])
def health(db: Annotated[Session, Depends(get_db)]):
    active = sentinel_v2_service if settings.sentinel_active_version == "v2" else sentinel_service
    stats = metrics(db, rows().c)
    return {
        "sentinel": active.is_loaded,
        "classifier": classifier.model is not None,
        "clamav": malware.health(),
        "presidio": privacy.engine is not None,
        "metrics": stats,
        "incidents": stats["malware"] + stats["suspicious"],
    }

import secrets
from datetime import timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func

from app.core.security import Actor
from app.core.superadmin import require_superadmin
from app.core.tenant import (
    OrganizationAccess,
    permitted,
    require_organization_membership,
    require_organization_owner,
)
from app.db.database import DB
from app.db.models import (
    AuditLog,
    Document,
    Invitation,
    Membership,
    Notification,
    OrganizationReport,
    Tenant,
    User,
)
from app.services.audit_service import record_audit_event
from app.services.document_service import visible_documents
from app.services.invitation_service import _hash_token
from app.services.public_library_service import _public_doc_filter, _public_org_filter
from app.services.trust import now, require

router = APIRouter(prefix="/api", tags=["workspace"])
base = "/organizations/{organization_id}"


def log(db, a, action, resource, id):
    record_audit_event(
        db,
        tenant_id=a.tenant.id,
        actor_user_id=a.user.id,
        action=action,
        entity_type=resource,
        entity_id=str(id),
    )
    db.commit()
    return {"action": action}


@router.post(base + "/leave")
def leave(
    db: DB, a: Annotated[OrganizationAccess, Depends(require_organization_membership)]
):
    require(a.membership.role != "owner", "Transfer ownership before leaving.")
    db.delete(a.membership)
    return log(db, a, "membership.left", "user", a.user.id)


@router.post(base + "/transfer/{user_id}")
def transfer(
    user_id: str,
    db: DB,
    a: Annotated[OrganizationAccess, Depends(require_organization_owner)],
):
    target = (
        db.query(Membership)
        .join(User)
        .filter(
            Membership.tenant_id == a.tenant.id,
            Membership.user_id == user_id,
            Membership.status == "active",
            User.is_active.is_(True),
        )
        .with_for_update()
        .first()
    )
    require(target and target.role != "owner", "Select another active member.")
    target.role = "owner"
    a.membership.role = "admin"
    db.add(Notification(user_id=user_id, message="You now own " + a.tenant.name))
    return log(db, a, "ownership.transferred", "user", user_id)


@router.post(base + "/invitations/{id}/resend")
def resend(
    id: UUID,
    db: DB,
    a: Annotated[OrganizationAccess, Depends(permitted("members.invite"))],
):
    i = (
        db.query(Invitation)
        .filter_by(id=id, tenant_id=a.tenant.id)
        .with_for_update()
        .first()
    )
    require(
        i
        and i.status in ("expired", "pending")
        and (i.role != "admin" or a.membership.role == "owner")
    )
    require(
        not db.query(Invitation)
        .filter(
            Invitation.id != id,
            Invitation.tenant_id == i.tenant_id,
            Invitation.status == "pending",
            func.lower(Invitation.invited_email) == i.invited_email.lower(),
        )
        .first(),
        "A newer invitation is pending.",
    )
    i.token_hash = _hash_token(secrets.token_urlsafe(32))
    i.expires_at = now() + timedelta(days=7)
    i.status = "pending"
    recipient = (
        db.query(User).filter(func.lower(User.email) == i.invited_email.lower()).first()
    )
    if recipient:
        db.add(
            Notification(
                user_id=recipient.id, message="Invitation renewed for " + a.tenant.name
            )
        )
    return log(db, a, "invitation.resent", "invitation", id)


@router.get(base + "/overview")
def overview(
    db: DB, a: Annotated[OrganizationAccess, Depends(require_organization_membership)]
):
    docs = visible_documents(db, a).filter_by(archived=False)
    # Group the already tenant- and role-filtered rows once.
    rows = (
        docs.with_entities(
            Document.scan_status,
            func.count(),
            func.count().filter(
                Document.visibility == "internal", Document.origin == "member"
            ),
            func.count().filter(Document.publication_status == "published"),
            func.count().filter(
                Document.origin == "external", Document.review_status == "received"
            ),
        )
        .group_by(Document.scan_status)
        .all()
    )
    activity = (
        db.query(AuditLog)
        .filter_by(tenant_id=a.tenant.id)
        .order_by(AuditLog.created_at.desc())
        .limit(10)
    )
    return {
        "verification": a.tenant.verification,
        "screening": {status: count for status, count, *_ in rows},
        "internal": sum(row[2] for row in rows),
        "published": sum(row[3] for row in rows),
        "pending": sum(row[4] for row in rows),
        "activity": [
            {"action": e.action, "at": e.created_at}
            for e in activity
            if not e.action.startswith("application.")
        ],
    }


@router.get(base + "/audit")
def audit(
    db: DB,
    page: int = 1,
    *,
    a: Annotated[OrganizationAccess, Depends(permitted("audit.read"))],
):
    return [
        {
            "action": e.action,
            "at": e.created_at,
            "actor": e.actor_user_id or e.details.get("actor_id"),
            "resource": e.entity_id,
        }
        for e in db.query(AuditLog)
        .filter_by(tenant_id=a.tenant.id)
        .order_by(AuditLog.created_at.desc())
        .offset(max(0, page - 1) * 50)
        .limit(50)
    ]


@router.get("/me/feed")
def feed(db: DB, user: Actor):
    recent = (
        db.query(
            Document.id,
            Document.public_title,
            func.max(AuditLog.created_at).label("last"),
        )
        .join(Tenant, Tenant.id == Document.tenant_id)
        .join(AuditLog, AuditLog.entity_id == Document.id)
        .filter(
            AuditLog.actor_user_id == user.id,
            AuditLog.action == "library.read",
            _public_org_filter(),
            _public_doc_filter(is_authenticated=True),
        )
        .group_by(Document.id)
        .order_by(func.max(AuditLog.created_at).desc())
        .limit(8)
    )
    return {
        "notifications": [
            {"message": n.message, "at": n.created_at}
            for n in db.query(Notification)
            .filter_by(user_id=user.id)
            .order_by(Notification.created_at.desc())
            .limit(25)
        ],
        "recent": [dict(row._mapping) for row in recent],
    }


class Report(BaseModel):
    kind: Literal["membership", "contact", "impersonation", "ownership dispute"]
    message: str = Field(min_length=5, max_length=1000)


@router.post("/public/organizations/{slug}/reports")
def report(slug: str, body: Report, user: Actor, db: DB):
    org = db.query(Tenant).filter(Tenant.slug == slug, _public_org_filter()).first()
    if not org:
        raise HTTPException(404, "Organization unavailable.")
    row = OrganizationReport(tenant_id=org.id, user_id=user.id, **body.model_dump())
    db.add(row)
    db.flush()
    private = body.kind in ("membership", "contact")
    if private:
        for m in db.query(Membership).filter(
            Membership.tenant_id == org.id,
            Membership.role.in_(["owner", "admin"]),
            Membership.status == "active",
        ):
            db.add(
                Notification(
                    user_id=m.user_id,
                    message=f"{org.name} / {body.kind} from {user.email} / {body.message}",
                )
            )
    record_audit_event(
        db,
        tenant_id=org.id if private else None,
        actor_user_id=user.id,
        action="report." + body.kind,
        entity_type="report",
        entity_id=str(row.id),
        details={"organization_id": org.organization_id},
    )
    db.commit()
    return {"id": row.id}


@router.get("/admin/reports", dependencies=[Depends(require_superadmin)])
def reports(db: DB):
    return [
        {
            "organization": o.organization_id,
            "kind": r.kind,
            "message": r.message,
            "reporter": r.user_id,
            "at": r.created_at,
        }
        for r, o in db.query(OrganizationReport, Tenant)
        .join(Tenant)
        .filter(OrganizationReport.kind.in_(["impersonation", "ownership dispute"]))
        .order_by(OrganizationReport.created_at.desc())
    ]

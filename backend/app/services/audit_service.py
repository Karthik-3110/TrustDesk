from typing import Any


from sqlalchemy.orm import Session

from app.db.models import AuditLog, Tenant


def record_audit_event(
    db: Session,
    *,
    tenant_id: str | None,
    actor_user_id: str | None,
    action: str,
    entity_type: str,
    entity_id: str,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Append an audit log entry inside the current database transaction."""
    details = dict(details or {})
    for key in ("review_notes", "email", "invited_email", "target_email"):
        details.pop(key, None)
    if tenant_id:
        details["organization_id"] = db.get(Tenant, tenant_id).organization_id
    details.update(
        actor_type="user" if actor_user_id else "superadmin",
        actor_id=actor_user_id or "platform_admin:1",
        outcome="failure" if "fail" in action else "success",
    )
    entry = AuditLog(
        tenant_id=tenant_id,
        actor_user_id=actor_user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details or {},
    )
    db.add(entry)
    return entry

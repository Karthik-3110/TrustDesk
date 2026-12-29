from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.core.superadmin import require_superadmin
from app.db.database import get_db
from app.db.models import (
    Challenge,
    Evidence,
    Membership,
    PlatformSettings,
    Tenant,
    User,
)
from app.db.models import OrganizationRequest as Application
from app.services import screening_service as screening
from app.services import storage_service as storage
from app.services import trust as t
from app.services.risk_engine import persist

router = APIRouter(prefix="/api/applications", tags=["verification"])
admin = APIRouter(
    prefix="/api/admin/applications",
    dependencies=[Depends(require_superadmin)],
    tags=["verification"],
)
DB = Annotated[Session, Depends(get_db)]
Actor = Annotated[User, Depends(get_current_user)]


def locked(db, id, user=None):
    r = db.query(Application).filter_by(id=id).with_for_update().first()
    if not r or user and r.requested_by_user_id != user.id:
        raise HTTPException(404, "Application unavailable.")
    t.require(r.status == "pending")
    if (
        r.target_id
        and user
        and not db.query(Membership)
        .join(Tenant)
        .filter(
            Tenant.id == r.target_id,
            Tenant.status == "active",
            Membership.user_id == user.id,
            Membership.role == "owner",
            Membership.status == "active",
        )
        .first()
    ):
        raise HTTPException(403, "Active ownership required.")
    return r


class Draft(BaseModel):
    fields: dict[str, Annotated[str, Field(max_length=1500)]] = Field(max_length=20)


@router.post("")
def create(body: Draft, user: Actor, db: DB, organization_id: str | None = None):
    t.require(db.get(PlatformSettings, 1).accept_requests, "Applications paused.")
    r = Application(
        requested_by_user_id=user.id,
        organization_name="Draft",
        organization_type="",
        purpose="",
        designation="",
        official_email="",
        stage="draft",
    )
    if organization_id:
        org = (
            db.query(Tenant)
            .join(Membership)
            .filter(
                Tenant.organization_id == organization_id,
                Tenant.status == "active",
                Membership.role == "owner",
                Membership.user_id == user.id,
                Membership.status == "active",
            )
            .with_for_update()
            .first()
        )
        if not org:
            raise HTTPException(403, "Active ownership required.")
        t.require(
            not db.query(Application)
            .filter_by(target_id=org.id, status="pending", requested_by_user_id=user.id)
            .first(),
            "Resume your existing application.",
        )
        r.target_id = org.id
    db.add(r)
    db.flush()
    return save(r.id, body, user, db)


@router.put("/{id}")
def save(id: UUID, body: Draft, user: Actor, db: DB):
    r = locked(db, id, user)
    t.require(r.stage not in t.REVIEW)
    t.require(body.fields.keys() <= t.Identity.model_fields.keys(), "Unknown fields.")
    db.query(Challenge).filter_by(request_id=id).update({"used": True})
    r.application = {k: v.strip() for k, v in body.fields.items() if v.strip()}
    r.organization_name = r.application.get("display_name", "Draft")[:150]
    r.checks = {}
    t.event(db, r, user.id, "saved", "draft")
    db.commit()
    return {"id": id}


@router.post("/{id}/begin")
def begin(id: UUID, user: Actor, db: DB):
    r = locked(db, id, user)
    t.require(r.stage == "draft")
    try:
        a = t.Identity.model_validate(r.application)
    except ValidationError as e:
        raise HTTPException(
            422,
            [
                {
                    "loc": ["body", *[str(p) for p in i.get("loc", ())]],
                    "msg": i.get("msg", "Invalid value.").removeprefix("Value error, "),
                    "type": i.get("type", "value_error"),
                }
                for i in e.errors()
            ],
        ) from None
    r.application = a.model_dump(mode="json", exclude_none=True)
    r.organization_name = a.display_name
    r.organization_type = a.organization_type
    r.official_email = a.contact_email
    r.website = r.application.get("website")
    r.contact_person = a.applicant
    r.contact_email = a.email
    r.contact_number = a.phone
    r.description = a.description
    r.designation = a.designation
    r.purpose = a.relationship
    r.checks = {}
    r.purpose = a.relationship or "Organization workspace"
    r.website = r.application.get("website")
    t.event(db, r, user.id, "started", "email_pending")
    db.commit()
    return {"stage": r.stage}


@router.post("/{id}/{kind}/issue")
def issue(id: UUID, kind: Literal["email", "domain"], user: Actor, db: DB):
    return t.issue(db, locked(db, id, user), kind)


class Answer(BaseModel):
    code: str = Field(default="", max_length=100)


@router.post("/{id}/{kind}/verify")
def verify(id: UUID, kind: Literal["email", "domain"], body: Answer, user: Actor, db: DB):
    return t.verify(db, locked(db, id, user), kind, body.code.strip())


@router.post("/{id}/submit")
def submit(id: UUID, user: Actor, db: DB):
    r = locked(db, id, user)
    t.require(db.get(PlatformSettings, 1).accept_requests, "Applications paused.")
    if r.stage in t.REVIEW:
        return {"stage": r.stage}
    t.require(r.stage == "ready", "Please verify your email address before submitting.")
    r.submitted_at = t.now()
    t.event(db, r, user.id, "submitted", "under_review")
    db.commit()
    return {"stage": r.stage}


@router.post("/{id}/withdraw")
def withdraw(id: UUID, user: Actor, db: DB):
    r = locked(db, id, user)
    t.event(db, r, user.id, "withdrawn", "withdrawn")
    r.status = "withdrawn"
    db.commit()
    return {"stage": r.stage}


@router.post("/{id}/evidence")
def upload(id: UUID, file: UploadFile, user: Actor, db: DB):
    r = locked(db, id, user)
    t.require(
        r.stage in {"ready", "email_pending", "domain_pending"},
        "Begin verification before uploading.",
    )
    name, ext, data = screening.validate_upload(file)
    uid = user.id
    db.rollback()
    report = {"purpose": "verification"}
    result, _ = screening.screen(data, ext, (uid, id), report, (uid, id))
    r = locked(db, id, user)
    t.require(r.stage in {"ready", "email_pending", "domain_pending"})
    scan = result["scan_status"]
    key = storage.save_document_bytes(tenant_id="verification-" + str(id), extension=ext, data=data)
    try:
        evidence = Evidence(request_id=id, name=name, scan=scan, storage_key=key)
        persist(evidence, report)
        db.add(evidence)
        if evidence.security_decision == "QUARANTINE":
            t.event(db, r, user.id, "malware_incident")
        t.event(db, r, user.id, "evidence_" + scan)
        db.commit()
    except Exception:
        if key:
            storage.delete_storage_file(key)
        raise
    return {"scan": scan}


@admin.get("/{id}/evidence/{eid}")
def download(id: UUID, eid: UUID, db: DB):
    r = db.query(Application).filter_by(id=id).with_for_update().first()
    e = db.query(Evidence).filter_by(request_id=id, id=eid, scan="safe").first()
    path = e and storage.resolve_storage_path(e.storage_key)
    if not path or r.stage not in t.REVIEW | {"approved", "rejected"}:
        raise HTTPException(404, "Evidence unavailable.")
    t.event(db, r, None, "evidence_access")
    db.commit()
    return FileResponse(
        path,
        filename=e.name,
        media_type="application/octet-stream",
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


class Decision(BaseModel):
    action: Literal["legal", "authorization", "more", "failed"]
    note: str = Field(min_length=5, max_length=1500)
    registry: str = Field(default="", max_length=500)
    discrepancies: str = Field(default="", max_length=500)
    confirmation: str = Field(default="", max_length=500)


@admin.post("/{id}/review")
def review(id: UUID, body: Decision, db: DB):
    r = locked(db, id)
    k = body.action
    t.require(r.stage in t.REVIEW or r.stage == "legacy" and k == "more")
    t.require(len(body.note.strip()) >= 5, "Enter a message for the applicant.")
    if k == "more":
        stage = "additional_information_required"
        r.review_notes = body.note.strip()
        r.checks = {**r.checks, "info_requested_at": t.now().isoformat()}
        t.event(db, r, None, k, stage, body.note.strip())
    elif k == "legal":
        stage = "under_review"
        r.checks = {**r.checks, "legal": t.now().isoformat()}
        t.event(db, r, None, k, stage, body.note.strip())
    elif k == "authorization":
        stage = "under_review"
        r.checks = {**r.checks, "authorization": t.now().isoformat()}
        t.event(db, r, None, k, stage, body.note.strip())
    else:
        stage = "additional_information_required"
        r.review_notes = body.note.strip()
        t.event(db, r, None, k, stage, body.note.strip())
    db.commit()
    return {"stage": stage}


@router.post("/{id}/evidence/{eid}/rescan")
def retry_evidence(id: UUID, eid: UUID, db: DB, user: Actor):
    locked(db, id, user)
    e = db.query(Evidence).filter_by(request_id=id, id=eid).first()
    t.require(e and (not e.security_report or e.processing_status in ("FAILED", "PENDING")))
    stamp = e.screened_at
    report = {"purpose": "verification"}
    result, _ = screening.rescreen(db, e, (user.id, id), report, user.id)
    r = locked(db, id, user)
    e = db.query(Evidence).filter_by(request_id=id, id=eid).with_for_update().first()
    t.require(e and stamp == e.screened_at)
    persist(e, report)
    e.scan = result["scan_status"]
    t.event(
        db,
        r,
        user.id,
        "malware_incident" if e.security_decision == "QUARANTINE" else "evidence_" + e.scan,
    )
    db.commit()
    return {"scan": e.scan}

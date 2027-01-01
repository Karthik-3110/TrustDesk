"""Request exchange. Tenant ownership is inherited through immutable request foreign keys."""

import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from fastapi.responses import FileResponse
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import aliased

from app.api import exchange_responses as views
from app.core.config import settings
from app.core.security import Actor, get_optional_current_user
from app.core.tenant import (
    PERMISSIONS,
    OrganizationAccess,
    permitted,
    require_organization_membership,
)
from app.db.database import DB, SessionLocal
from app.db.models import Attachment as File
from app.db.models import DocumentRequest as R
from app.db.models import (
    ExchangeMail,
    Membership,
    Notification,
    Tenant,
    User,
)
from app.db.models import RequestInvite as Invite
from app.db.models import Submission as S
from app.db.models import SubmissionEvent as Event
from app.services import document_matching as matching
from app.services.audit_service import record_audit_event
from app.services.document_classifier import Category, ExpectedType
from app.services.document_classifier import current as classification_current
from app.services.document_evidence import ALIASES, suggestions
from app.services.invitation_service import _hash_token
from app.services.publishing_service import public_org_filter
from app.services.risk_engine import applicant_view, decide, persist, report_view
from app.services.screening_service import MIME, screen, validate_upload
from app.services.sentinel_service import VERSION
from app.services.storage_service import (
    compute_sha256,
    delete_storage_file,
    resolve_storage_path,
    save_document_bytes,
)
from app.services.trust import send_mail

router = APIRouter(prefix="/api/exchange", tags=["Document exchange"])
ORG = "/organizations/{organization_id}"
Page = Annotated[int, Query(ge=1, le=1000000)]
SIZE = 12
PENDING = ("SUBMITTED", "UNDER_REVIEW", "RESUBMITTED")
CLEAR = ("SAFE", "CLEARED")
MB = 1024**2
FORMATS = [k[1:] for k in MIME]
BASE = settings.allowed_origins[0].rstrip("/")


def now():
    return datetime.now(UTC)


def check(ok, msg="This action is unavailable in the current state.", status=409):
    if not ok:
        raise HTTPException(status, msg)


def found(obj):
    check(obj is not None, "Resource unavailable.", 404)
    return obj


def code(obj):
    return ("R" if isinstance(obj, R) else "S") + f"{obj.id:03d}"


def audit(db, r, user, action, s=None):
    record_audit_event(
        db,
        tenant_id=r.tenant_id,
        actor_user_id=user.id,
        action="exchange." + action,
        entity_type="submission" if s else "document_request",
        entity_id=code(s or r),
    )


def event(
    db, r, s, user, action, feedback="", notes="", file=None, confirmed_type=None
):
    s.version += 1
    db.add(
        Event(
            submission_id=s.id,
            actor=user.id,
            action=action,
            status=s.status,
            feedback=feedback,
            notes=notes,
            confirmed_type=confirmed_type,
            attachment_id=file.id if file else None,
        )
    )
    audit(db, r, user, action, s)


def deliver(mid):
    with SessionLocal() as db:
        job = (
            db.query(ExchangeMail)
            .filter_by(id=mid, sent=False)
            .with_for_update(skip_locked=True)
            .first()
        )
        if not job:
            return
        notice = db.get(Notification, job.notification_id)
        user = db.get(User, notice.user_id)
        if user.is_active and user.email_verified:
            job.attempts += 1
            try:
                send_mail(
                    user.email,
                    "TrustDesk - Document exchange",
                    body="You have a document exchange update. Sign in to view it.\n"
                    + BASE
                    + notice.link,
                )
                job.sent = True
            except HTTPException:
                job.sent = False
            db.commit()


def notify(db, uid, message, link, tasks=None):
    n = Notification(user_id=uid, message=message, link=link)
    db.add(n)
    if tasks:
        db.flush()
        job = ExchangeMail(notification_id=n.id)
        db.add(job)
        db.flush()
        tasks.add_task(deliver, job.id)


def staff(db, r, s, message, security=False):
    org = db.get(Tenant, r.tenant_id)
    targets = (
        db.query(Membership.user_id)
        .filter_by(tenant_id=r.tenant_id, status="active")
        .filter(
            Membership.role.in_(
                ["owner", "admin"] if security else ["owner", "admin", "reviewer"]
            )
        )
    )
    for (uid,) in targets:
        if uid != s.applicant:
            notify(
                db,
                uid,
                message + " · " + code(s),
                "/organization/incoming/"
                + ("security" if security else str(s.id))
                + "?org="
                + org.organization_id,
            )


class Body(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, str_max_length=4000
    )


class Requirement(Body):
    expected_type: ExpectedType | None = None
    suggested_type: bool = False
    name: str = Field("", max_length=120)
    description: str = ""
    required: bool = True
    instructions: str = ""
    formats: list[
        Literal["pdf", "docx", "jpeg", "jpg", "png", "bmp", "webp", "tiff"]
    ] = Field(min_length=1, max_length=len(MIME))

    @model_validator(mode="before")
    @classmethod
    def certificate_defaults(cls, value):
        if isinstance(value, dict) and "formats" not in value:
            name = value.get("name")
            kind = value.get("expected_type")
            if kind == "CERTIFICATE" or (
                not kind
                and isinstance(name, str)
                and suggestions(name) == ["CERTIFICATE"]
            ):
                return {**value, "formats": ["pdf", "png", "jpg", "jpeg"]}
        return value

    @field_validator("formats", mode="before")
    @classmethod
    def normalize_formats(cls, value):
        if isinstance(value, list):
            return [
                v.lower().removeprefix(".") if isinstance(v, str) else v for v in value
            ]
        return value

    mb: int = Field(ge=1, le=settings.max_upload_bytes // MB)
    files: int = Field(ge=1, le=settings.max_upload_files)


class Spec(Body):
    title: str = Field("", max_length=160)
    description: str = ""
    instructions: str = ""
    contact: EmailStr | Literal[""] = ""
    department: str = Field("", max_length=120)
    category: str = Field("", max_length=100)
    visibility: Literal["PUBLIC", "PRIVATE"] = "PRIVATE"
    start: AwareDatetime | None = None
    deadline: AwareDatetime | None = None
    capacity: int | None = Field(None, ge=1, le=1000000)
    resubmit: bool = True
    attempts: int | None = Field(None, ge=1, le=100)
    withdrawal: bool = False
    requirements: list[Requirement] = Field(default_factory=list, max_length=50)


def effective():
    return case(
        (R.status.notin_(["OPEN", "PAUSED"]), R.status),
        (R.deadline <= func.now(), "EXPIRED"),
        (R.status == "PAUSED", "PAUSED"),
        (R.start > func.now(), "SCHEDULED"),
        else_="OPEN",
    )


def state(r):
    if r.status in ("OPEN", "PAUSED"):
        if r.deadline and r.deadline <= now():
            return "EXPIRED"
        if r.status == "OPEN" and r.start and r.start > now():
            return "SCHEDULED"
    return r.status


def request_data(r, t):
    return dict(
        **r.spec,
        id=r.id,
        code=code(r),
        organization=t.name,
        org=t.organization_id,
        verification=t.verification,
        logo=t.logo_url,
        status=state(r),
        created=r.created_at,
        updated=r.updated,
    )


def authorize(a, permission):
    check(
        permission in PERMISSIONS[a.membership.role], "Insufficient permissions.", 403
    )


def owned(db, a, rid):
    return found(
        db.query(R).filter_by(id=rid, tenant_id=a.tenant.id).with_for_update().first()
    )


def public(db, r):
    return (
        db.query(Tenant).filter(Tenant.id == r.tenant_id, public_org_filter()).first()
    )


def publish(db, r):
    p = r.spec
    for key in ["title", "description", "category"]:
        check(p[key], "Enter a " + key + ".", 422)
    check(
        r.deadline and r.deadline > now() and (not r.start or r.start < r.deadline),
        "Set a future deadline after the start.",
        422,
    )
    check(
        p["requirements"] and all(d["name"] for d in p["requirements"]),
        "Add and name each requirement.",
        422,
    )
    check(
        any(d["required"] for d in p["requirements"]),
        "Choose at least one required document.",
        422,
    )
    check(
        r.visibility == "PRIVATE" or public(db, r),
        "Only verified public organizations can publish publicly.",
        403,
    )
    requirements = matching.resolve([dict(item) for item in p["requirements"]])
    check(
        all(
            item.get("expected_type") or len(suggestions(item["name"])) < 2
            for item in requirements
        ),
        "Choose the intended type for each ambiguous requirement.",
        422,
    )
    r.spec = {**p, "requirements": requirements}
    r.status = "OPEN"


@router.get("/limits")
def limits(user: Actor):
    return {
        "type_aliases": ALIASES,
        "formats": FORMATS,
        "mb": settings.max_upload_bytes // MB,
        "files": settings.max_upload_files,
    }


@router.post(ORG + "/requests", status_code=201)
@router.put(ORG + "/requests/{rid}")
def save(
    body: Spec,
    db: DB,
    a: Annotated[OrganizationAccess, Depends(permitted("requests.update"))],
    rid: int | None = None,
    release: bool = False,
):
    authorize(a, "requests.update" if rid else "requests.create")
    r = (
        owned(db, a, rid)
        if rid
        else R(tenant_id=a.tenant.id, creator=a.user.id, status="DRAFT")
    )
    check(
        r.status == "DRAFT",
        "Published requirements are locked. Duplicate the request to edit.",
    )
    for field in ("title", "start", "deadline", "capacity", "visibility"):
        setattr(r, field, getattr(body, field))
    r.spec = body.model_dump(mode="json")
    matching.resolve(r.spec["requirements"])
    db.add(r)
    db.flush()
    audit(db, r, a.user, "updated" if rid else "created")
    if release:
        authorize(a, "requests.publish")
        publish(db, r)
        audit(db, r, a.user, "published")
    result = request_data(r, a.tenant)
    db.commit()
    return result


@router.get(ORG + "/requests/{rid}")
def manage(
    rid: int,
    db: DB,
    a: Annotated[OrganizationAccess, Depends(permitted("requests.read"))],
):
    r = owned(db, a, rid)
    return dict(
        **request_data(r, a.tenant),
        invitations=[
            {
                "email": i.email,
                "expires": i.expires,
                "revoked": i.revoked,
                "delivery": i.delivery,
            }
            for i in db.query(Invite)
            .filter_by(request_id=rid)
            .order_by(Invite.id.desc())
        ],
    )


@router.post(ORG + "/requests/{rid}/{action}")
def transition(
    rid: int,
    action: Literal[
        "publish", "pause", "resume", "close", "archive", "duplicate", "delete"
    ],
    db: DB,
    a: Annotated[OrganizationAccess, Depends(permitted("requests.update"))],
):
    r = owned(db, a, rid)
    if action in ("publish", "archive", "close"):
        authorize(a, "requests." + action)
    if action == "duplicate":
        r = R(
            tenant_id=r.tenant_id,
            creator=a.user.id,
            title=r.title,
            visibility=r.visibility,
            capacity=r.capacity,
            spec={**r.spec, "start": None, "deadline": None},
        )
        db.add(r)
        db.flush()
    elif action == "delete":
        check(r.status == "DRAFT" and not db.query(S).filter_by(request_id=rid).first())
        db.delete(r)
    elif action == "publish":
        check(r.status == "DRAFT")
        publish(db, r)
    else:
        allowed, target = {
            "pause": (["OPEN", "SCHEDULED"], "PAUSED"),
            "resume": (["PAUSED"], "OPEN"),
            "close": (["OPEN", "SCHEDULED", "PAUSED"], "CLOSED"),
            "archive": (["CLOSED", "EXPIRED"], "ARCHIVED"),
        }[action]
        check(state(r) in allowed)
        r.status = target
    audit(db, r, a.user, action)
    result = request_data(r, a.tenant)
    db.commit()
    return result


class Invitation(Body):
    email: EmailStr
    days: int = Field(7, ge=1, le=90)
    action: Literal["invite", "resend", "revoke"] = "invite"


def send_invite(iid, digest, token, rid):
    with SessionLocal() as db:
        i = db.query(Invite).filter_by(id=iid, digest=digest, revoked=False).first()
        if not i:
            return
        try:
            send_mail(
                i.email,
                "TrustDesk - Private document request",
                body=f"Sign in with this verified email to open your private request:\n{BASE}/apply/{rid}#invite={token}",
            )
            result = "sent"
        except HTTPException:
            result = "failed"
        db.query(Invite).filter_by(id=iid, digest=digest).update({"delivery": result})
        db.commit()


@router.post(ORG + "/invitations/{rid}")
def invite(
    rid: int,
    body: Invitation,
    db: DB,
    tasks: BackgroundTasks,
    a: Annotated[OrganizationAccess, Depends(permitted("requests.invite"))],
):
    r = owned(db, a, rid)
    email = body.email.lower()
    check(r.visibility == "PRIVATE" and r.status != "DRAFT")
    i = db.query(Invite).filter_by(request_id=rid, email=email).first()
    if body.action == "revoke":
        found(i).revoked = True
    else:
        check(r.status in ("OPEN", "PAUSED"), "Request closed.")
        check(not i or body.action == "resend", "Already invited. Use resend.")
        token = secrets.token_urlsafe(32)
        i = i or Invite(request_id=rid, email=email)
        i.revoked = False
        i.digest = _hash_token(token)
        i.expires = now() + timedelta(days=body.days)
        i.delivery = "queued"
        db.add(i)
        db.flush()
        tasks.add_task(send_invite, i.id, i.digest, token, r.id)
        recipient = (
            db.query(User)
            .filter(func.lower(User.email) == email, User.email_verified)
            .first()
        )
        if recipient:
            notify(
                db,
                recipient.id,
                "Private request from " + a.tenant.name,
                f"/apply/{rid}",
            )
    audit(db, r, a.user, body.action)
    db.commit()
    return {"ok": True}


def invited(user):
    return select(Invite.request_id).where(
        Invite.email == user.email.lower(),
        Invite.revoked.is_(False),
        Invite.expires > func.now(),
    )


def access(db, r, user, token=None):
    t = found(db.get(Tenant, r.tenant_id))
    check(t.status == "active" and r.status != "DRAFT", "Request unavailable.", 404)
    if r.visibility == "PUBLIC":
        found(public(db, r))
    else:
        check(user and user.email_verified, "Sign in with the invited email.", 403)
        i = (
            db.query(Invite)
            .filter_by(request_id=r.id, email=user.email.lower(), revoked=False)
            .first()
        )
        check(
            i
            and i.expires > now()
            and (token is None or secrets.compare_digest(i.digest, _hash_token(token))),
            "Invitation expired, revoked or for another email.",
            403,
        )
    return t


def discover(db, user=None):
    q = db.query(R, Tenant).join(Tenant, Tenant.id == R.tenant_id)
    if user:
        return q.filter(
            Tenant.status == "active",
            R.visibility == "PRIVATE",
            R.id.in_(invited(user)),
            effective().in_(["SCHEDULED", "OPEN", "PAUSED"]),
        )
    return q.filter(
        public_org_filter(), R.visibility == "PUBLIC", effective() == "OPEN"
    )


class Filters(BaseModel):
    page: Page = 1
    q: str = Field("", max_length=160)
    status: str = ""
    visibility: str = ""
    category: str = ""
    industry: str = ""
    org: str = ""
    organization: str = ""
    before: AwareDatetime | None = None
    after: AwareDatetime | None = None
    sort: str = "newest"
    reviewer: str = ""
    security: str = ""
    request: str = ""


def request_page(db, q, f, user=None, manager=False):
    if f.q:
        q = q.filter(or_(R.title.icontains(f.q), Tenant.name.icontains(f.q)))
    if f.org:
        q = q.filter(Tenant.slug == f.org)
    if f.organization:
        q = q.filter(Tenant.name.icontains(f.organization))
    if f.category:
        q = q.filter(R.spec["category"].astext.icontains(f.category))
    if f.industry:
        q = q.filter(Tenant.industry.icontains(f.industry))
    if f.status:
        q = q.filter(effective() == f.status)
    if f.visibility:
        q = q.filter(R.visibility == f.visibility)
    if f.before:
        q = q.filter(R.deadline <= f.before)
    if f.after:
        q = q.filter(R.created_at >= f.after)
    order = {"oldest": R.id, "deadline": R.deadline, "title": R.title}.get(
        f.sort, R.id.desc()
    )
    rows = q.order_by(order, R.id).offset((f.page - 1) * SIZE).limit(SIZE).all()
    if not rows and f.page == 1:
        return {"total": 0, "size": SIZE, "items": []}
    apps = db.query(S).filter(S.request_id.in_([r.id for r, t in rows]))
    counts = (
        dict(
            apps.filter(S.submitted.isnot(None))
            .with_entities(S.request_id, func.count())
            .group_by(S.request_id)
            .all()
        )
        if manager
        else {}
    )
    mine = (
        {s.request_id: s for s in apps.filter(S.applicant == user.id)} if user else {}
    )
    return {
        "total": q.count(),
        "size": SIZE,
        "items": [
            dict(
                **request_data(r, t),
                count=counts.get(r.id, 0),
                application=mine[r.id].id if r.id in mine else None,
                progress=mine[r.id].status if r.id in mine else None,
            )
            for r, t in rows
        ],
    }


@router.get("/available", response_model=views.RequestPage)
def available(
    db: DB,
    f: Annotated[Filters, Query()],
    user: Annotated[User | None, Depends(get_optional_current_user)],
):
    return request_page(db, discover(db), f, user)


@router.get("/invited", response_model=views.RequestPage)
def invitations(db: DB, user: Actor, f: Annotated[Filters, Query()]):
    return request_page(db, discover(db, user), f, user)


@router.get(ORG + "/requests", response_model=views.RequestPage)
def requests(
    db: DB,
    f: Annotated[Filters, Query()],
    a: Annotated[OrganizationAccess, Depends(permitted("requests.read"))],
):
    return request_page(
        db,
        db.query(R, Tenant)
        .join(Tenant, Tenant.id == R.tenant_id)
        .filter(R.tenant_id == a.tenant.id),
        f,
        manager=True,
    )


@router.get("/apply/{rid}", response_model=views.RequestView)
def view(
    rid: int, db: DB, user: Annotated[User | None, Depends(get_optional_current_user)]
):
    r = found(db.get(R, rid))
    check(r.visibility == "PUBLIC", "Sign in to open this invitation.", 403)
    return request_data(r, access(db, r, user))


class Claim(Body):
    token: str | None = None


@router.post("/apply/{rid}")
def claim(rid: int, body: Claim, user: Actor, db: DB):
    r = found(db.get(R, rid))
    t = access(db, r, user, body.token)
    s = db.query(S).filter_by(request_id=rid, applicant=user.id).first()
    spec = request_data(r, t)
    if s and s.requirement_snapshot is not None:
        spec["requirements"] = s.requirement_snapshot
    return dict(**spec, application=s.id if s else None)


def lock_request(db, rid):
    # Lock order matches organization writes. Re-read after any wait.
    tid = found(db.scalar(select(R.tenant_id).where(R.id == rid)))
    found(db.query(Tenant).filter_by(id=tid).with_for_update(read=True).first())
    return found(
        db.query(R).filter_by(id=rid).populate_existing().with_for_update().first()
    )


def applicant(db, user, sid, write=False):
    rid = found(
        db.scalar(select(S.request_id).where(S.id == sid, S.applicant == user.id))
    )
    r = lock_request(db, rid) if write else found(db.get(R, rid))
    access(db, r, user)
    q = db.query(S).filter_by(id=sid, applicant=user.id)
    return r, found((q.with_for_update() if write else q).first())


def incoming(db, a, sid):
    row = found(
        db.query(R, S)
        .join(S, S.request_id == R.id)
        .filter(R.tenant_id == a.tenant.id, S.id == sid, S.submitted.isnot(None))
        .with_for_update()
        .first()
    )
    check(
        row[1].applicant != a.user.id,
        "Use My Submissions for your own application.",
        403,
    )
    return row


def writable(db, r, s=None):
    correction = s and s.status == "CORRECTION_REQUESTED"
    check(not s or correction or s.status == "DRAFT", "Submitted files are locked.")
    due = (s.correction_due if correction else None) or r.deadline
    check(
        r.status == "OPEN"
        and (not r.start or r.start <= now())
        and due
        and due > now(),
        "Request paused, closed or outside the submission window.",
    )
    if correction:
        check(
            r.spec["resubmit"]
            and (not r.spec["attempts"] or s.revision < r.spec["attempts"]),
            "Resubmission limit reached.",
        )
    elif r.capacity:
        check(
            db.query(S).filter(S.request_id == r.id, S.submitted.isnot(None)).count()
            < r.capacity,
            "Submission capacity reached.",
        )


@router.post("/apply/{rid}/start")
def start(rid: int, db: DB, user: Actor):
    r = lock_request(db, rid)
    access(db, r, user)
    s = db.query(S).filter_by(request_id=rid, applicant=user.id).first()
    if not s:
        writable(db, r)
        s = S(request_id=rid, applicant=user.id)
        db.add(s)
        db.flush()
        event(db, r, s, user, "application_created")
    sid = s.id
    db.commit()
    return {"id": sid}


def current(db, s):
    return (
        db.query(File)
        .filter_by(submission_id=s.id, current=True)
        .order_by(File.slot)
        .all()
    )


def duplicate_peers(files):
    # Only current relationships in this submission. Never compare scan history.
    by_hash = {}
    peers = {}
    for d in files:
        if not d.current or not d.checksum_sha256:
            continue
        other = by_hash.setdefault((d.submission_id, d.checksum_sha256), d)
        if other.id != d.id:
            peers[d.id] = other
            peers.setdefault(other.id, d)
    return peers


def duplicate_report(d, peer):
    report = d.security_report
    flag = "APPLICATION" if peer else "NONE"
    if not report or report.get("duplicate") == flag:
        return report
    revised = decide({**report, "duplicate": flag})
    # Advisory maintenance must never change any security clearance.
    if revised["blocking_reasons"] != report.get("blocking_reasons"):
        return {**report, "duplicate": flag}
    return revised


def sync_duplicates(db, s):
    files = current(db, s)
    peers = duplicate_peers(files)
    for d in files:
        report = duplicate_report(d, peers.get(d.id))
        if report != d.security_report:
            d.security_report = report
            d.security_decision = report["final_decision"]


def fresh(s, version):
    check(version == s.version, "This submission changed. Refresh before continuing.")


def extension(name):
    return Path(name).suffix.lower()


def upload_target(db, r, s, idx, replace, version):
    fresh(s, version)
    writable(db, r, s)
    requirements = r.spec["requirements"]
    check(0 <= idx < len(requirements), "Invalid requirement.", 422)
    req = requirements[idx]
    files = [d for d in current(db, s) if d.requirement == idx]
    old = next((d for d in files if d.id == replace), None)
    if replace is not None:
        found(old)
    if s.status == "CORRECTION_REQUESTED":
        check(
            old and (not old.locked or old.decision == "REPLACEMENT_REQUIRED"),
            "Only requested files may be replaced.",
            403,
        )
    check(old or len(files) < req["files"], "File count exceeded.")
    return req, old


def exchange_status(scan, report):
    if report.get("final_decision") == "QUARANTINE":
        return "SUSPICIOUS"
    if report.get("processing_status") != "COMPLETE":
        return "FAILED"
    return {
        "safe": "SAFE",
        "requires_review": "REVIEW",
        "suspicious": "SUSPICIOUS",
    }.get(scan["scan_status"], "FAILED")


@router.post("/mine/{sid}/upload")
def upload(
    sid: int,
    user: Actor,
    db: DB,
    file: UploadFile,
    requirement: int = Form(),
    version: int = Form(),
    replace: int | None = Form(None),
    progress: Annotated[UUID | None, Form()] = None,
):
    r, s = applicant(db, user, sid)
    req, target = upload_target(db, r, s, requirement, replace, version)
    name, ext, data, detected_mime = validate_upload(file)
    check(ext[1:] in req["formats"], "Format not allowed for this requirement.", 415)
    check(
        len(data) <= req["mb"] * MB, "File exceeds this requirement's size limit.", 413
    )
    checksum = compute_sha256(data)
    if target:
        check(
            target.checksum_sha256 != checksum,
            "This file is identical to the current version. Please select a different file if you want to replace it.",
        )
    uid, tid = user.id, r.tenant_id
    db.commit()
    key = None
    try:
        report = {"purpose": "external", "expected_type": req.get("expected_type")}
        scan, _ = screen(data, ext, (uid, progress), report, detected_mime=detected_mime, checksum=checksum)
        scan.pop("suspicious_chunks", None)
        security = exchange_status(scan, report)
        r, s = applicant(db, user, sid, True)
        req, old = upload_target(db, r, s, requirement, replace, version)
        check(
            req.get("expected_type") == report.get("expected_type"),
            "Requirement changed. Refresh first.",
        )
        key = save_document_bytes(tenant_id=tid, extension=ext, data=data)
        slot = (
            old.slot
            if old
            else (
                db.scalar(select(func.max(File.slot)).where(File.submission_id == sid))
                or 0
            )
            + 1
        )
        if old:
            old.current = False
            db.flush()
        d = File(
            submission_id=sid,
            requirement=requirement,
            slot=slot,
            version=(
                db.scalar(
                    select(func.max(File.version)).where(
                        File.submission_id == sid, File.slot == slot
                    )
                )
                + 1
            )
            if old
            else 1,
            filename=name,
            size=len(data),
            storage_key=key,
            scan=scan,
            security=security,
        )
        persist(d, report)
        db.add(d)
        db.flush()
        sync_duplicates(db, s)
        if d.security_decision == "QUARANTINE":
            event(db, r, s, user, "malware_incident", file=d)
        event(
            db, r, s, user, "document_replaced" if old else "document_uploaded", file=d
        )
        event(db, r, s, user, "screening_" + security.lower(), file=d)
        if security == "REVIEW":
            staff(db, r, s, "Security review required", True)
        db.commit()
    except Exception:
        delete_storage_file(key)
        raise
    return {"security": security}


@router.delete("/mine/{sid}/files/{fid}")
def remove(sid: int, fid: int, version: int, db: DB, user: Actor):
    r, s = applicant(db, user, sid, True)
    fresh(s, version)
    writable(db, r, s)
    d = found(
        db.query(File)
        .filter_by(id=fid, submission_id=sid, current=True, locked=False)
        .first()
    )
    d.current = False
    if s.status == "CORRECTION_REQUESTED":
        db.flush()
        found(
            db.query(File)
            .filter_by(submission_id=sid, slot=d.slot, locked=True)
            .order_by(File.version.desc())
            .first()
        ).current = True
    db.flush()
    sync_duplicates(db, s)
    event(db, r, s, user, "document_removed", file=d)
    db.commit()
    return {"ok": True}


def cleared(d):
    report = d.security_report
    return (
        d.security in CLEAR
        and bool(report)
        and report.get("security_status") in ("SAFE", "CLEARED")
        and report.get("submission_eligible")
        and decide(dict(report))["submission_eligible"]
    )


def validate_files(r, files):
    for idx, req in enumerate(r.spec["requirements"]):
        group = [d for d in files if d.requirement == idx]
        check(
            group or not req["required"],
            "Missing required document: " + req["name"],
            422,
        )
        check(
            len(group) <= req["files"]
            and all(
                extension(d.filename)[1:] in req["formats"] and d.size <= req["mb"] * MB
                for d in group
            ),
            "Check file requirements.",
            422,
        )
    for d in files:
        check(
            cleared(d),
            (d.security_report or {}).get("action")
            if d.security_report and not d.security_report.get("submission_eligible")
            else "Resolve all security checks before continuing.",
        )
        check(d.decision != "REPLACEMENT_REQUIRED", "Replace every requested file.")
        check(
            resolve_storage_path(d.storage_key),
            "A file is unavailable. Contact support.",
        )


class Application(Body):
    version: int
    message: str = ""
    phone: str = Field("", max_length=32, pattern=r"^[0-9+() .-]*$")
    confirm: bool = False


@router.post("/mine/{sid}/{action}")
def apply_changes(
    sid: int,
    action: Literal["save", "submit", "resubmit", "withdraw"],
    body: Application,
    db: DB,
    user: Actor,
    tasks: BackgroundTasks,
):
    r, s = applicant(db, user, sid, True)
    fresh(s, body.version)
    if action == "withdraw":
        check(r.spec["withdrawal"] and s.status in (*PENDING, "CORRECTION_REQUESTED"))
        s.status = "WITHDRAWN"
        staff(db, r, s, "Submission withdrawn")
    else:
        writable(db, r, s)
        correction = s.status == "CORRECTION_REQUESTED"
        if not correction:
            s.message, s.phone = body.message, body.phone
        if action != "save":
            check(body.confirm, "Confirm your information before submitting.", 422)
            check(correction == (action == "resubmit"))
            files = current(db, s)
            validate_files(r, files)
            for d in files:
                d.locked = True
            s.status = "RESUBMITTED" if correction else "SUBMITTED"
            s.revision += int(correction)
            s.correction_due = None
            s.submitted = now()
            message = "Resubmission received" if correction else "Submission received"
            staff(db, r, s, message)
            notify(
                db, user.id, message + " · " + r.title, f"/my-submissions/{sid}", tasks
            )
    event(db, r, s, user, action)
    db.flush()
    result = {"id": sid, "code": code(s), "status": s.status, "submitted": s.submitted}
    db.commit()
    return result


def reviewers(db, t):
    return (
        db.query(User)
        .join(Membership, Membership.user_id == User.id)
        .filter(
            Membership.tenant_id == t.id,
            Membership.status == "active",
            Membership.role.in_(["admin", "owner", "reviewer"]),
            User.is_active,
        )
    )


class Review(Body):
    version: int
    reviewer: str = ""
    file: int | None = None
    feedback: str = ""
    notes: str = ""
    due: AwareDatetime | None = None
    accept_remaining: bool = False  # legacy clients cannot bypass individual acceptance
    confirmed_type: Category | None = None


@router.post(ORG + "/incoming/{sid}/{action}", response_model=views.ReviewerDetail)
def review(
    sid: int,
    action: Literal[
        "assign",
        "start",
        "accept",
        "reopen",
        "confirm_type",
        "replace",
        "feedback",
        "corrections",
        "approve",
        "reject",
    ],
    body: Review,
    db: DB,
    tasks: BackgroundTasks,
    a: Annotated[OrganizationAccess, Depends(permitted("submissions.review"))],
):
    if action in ("approve", "reject", "corrections"):
        authorize(
            a,
            "submissions.request_corrections"
            if action == "corrections"
            else "submissions." + action,
        )
    r, s = incoming(db, a, sid)
    check(s.status in PENDING)
    files = current(db, s)
    policy = review_policy(r, s, files, a)
    file = next((d for d in files if d.id == body.file), None)
    if (
        action == "accept"
        and file
        and file.decision == "ACCEPTED"
        and policy["reviewing"]
        and cleared(file)
    ):
        return detail(db, r, s, a)
    fresh(s, body.version)
    if action == "assign":
        check(
            "submissions.assign" in PERMISSIONS[a.membership.role],
            "Assignment restricted.",
            403,
        )
        check(
            body.reviewer != s.applicant
            and reviewers(db, a.tenant).filter(User.id == body.reviewer).first(),
            "Select an eligible reviewer.",
            422,
        )
        check(s.reviewer != body.reviewer, "Already assigned.")
        s.reviewer = body.reviewer
        notify(
            db,
            s.reviewer,
            "Assigned " + code(s),
            f"/organization/incoming/{sid}?org=" + a.tenant.organization_id,
        )
    else:
        check(
            not s.reviewer
            or s.reviewer == a.user.id
            or a.membership.role in ("admin", "owner"),
            "Assigned to another reviewer.",
            403,
        )
        if action == "start":
            check(s.status != "UNDER_REVIEW")
            s.status = "UNDER_REVIEW"
            s.reviewer = s.reviewer or a.user.id
        else:
            check(s.status == "UNDER_REVIEW", "Start review first.")
            if action in ("replace", "reject"):
                check(
                    len(body.feedback) >= 5
                    and sum(x.isalnum() for x in body.feedback) >= 3,
                    "Explain the reason in at least five characters.",
                    422,
                )
            if action in ("accept", "replace", "feedback", "reopen", "confirm_type"):
                found(file)
                check(
                    action in policy["actions"].get(file.id, []),
                    "Action unavailable for this version.",
                )
                if action == "feedback":
                    check(body.feedback, "Enter document feedback.", 422)
                    file.feedback = body.feedback
                elif action == "confirm_type":
                    check(body.confirmed_type, "Select the actual document type.", 422)
                elif action == "reopen":
                    file.decision = "PENDING"
                elif action == "accept":
                    file.decision = "ACCEPTED"
                else:
                    file.decision = "REPLACEMENT_REQUIRED"
                    file.feedback = body.feedback
            elif action == "approve":
                check(policy["can_approve"], policy["approval_reason"])
                s.status = "APPROVED"
            elif action == "reject":
                s.status = "REJECTED"
            if action in ("replace", "corrections"):
                authorize(a, "submissions.request_corrections")
                check(
                    any(d.decision == "REPLACEMENT_REQUIRED" for d in files),
                    "Select a document and request replacement first.",
                )
                s.status = "CORRECTION_REQUESTED"
                s.correction_due = body.due
                writable(db, r, s)
        if action in (
            "start",
            "approve",
            "reject",
            "corrections",
            "replace",
            "feedback",
            "accept",
            "reopen",
        ):
            message = {
                "feedback": "Document feedback added",
                "accept": "Document accepted",
                "reopen": "Document review reopened",
            }.get(action, s.status.lower().replace("_", " "))
            notify(
                db,
                s.applicant,
                f"{a.tenant.name} · {r.title} · {message}",
                f"/my-submissions/{sid}",
                tasks if action != "start" else None,
            )
    if action not in ("accept", "replace", "feedback", "reopen", "confirm_type"):
        file = None
    event(
        db,
        r,
        s,
        a.user,
        action,
        body.feedback,
        body.notes,
        file,
        body.confirmed_type if action == "confirm_type" else None,
    )
    db.flush()
    result = detail(db, r, s, a)
    db.commit()
    return result


def review_policy(r, s, files, a):
    permissions = PERMISSIONS[a.membership.role]
    authorized = (
        "submissions.review" in permissions
        and s.applicant != a.user.id
        and (s.reviewer in (None, a.user.id) or a.membership.role in ("owner", "admin"))
    )
    reviewing = authorized and s.status == "UNDER_REVIEW"
    required = [i for i, req in enumerate(r.spec["requirements"]) if req["required"]]
    mandatory = [d for d in files if d.requirement in required]
    missing = len(set(required) - {d.requirement for d in mandatory})
    accepted = sum(d.decision == "ACCEPTED" for d in mandatory)
    actions = {}
    if reviewing:
        for d in files:
            if not d.locked or d.decision == "REPLACEMENT_REQUIRED":
                continue
            allowed = actions[d.id] = ["feedback"]
            if d.decision == "ACCEPTED":
                allowed.append("reopen")
            elif (
                r.spec["resubmit"]
                and "submissions.request_corrections" in permissions
                and (not r.spec["attempts"] or s.revision < r.spec["attempts"])
            ):
                allowed.append("replace")
            if cleared(d):
                if d.decision == "PENDING":
                    allowed.append("accept")
                if d.classification_status in ("UNCERTAIN", "MISMATCH", "UNAVAILABLE"):
                    allowed.append("confirm_type")
    reason = ""
    if not authorized or "submissions.approve" not in permissions:
        reason = "Approval requires the assigned reviewer or an administrator."
    elif not reviewing:
        reason = "Start review first." if s.status in PENDING else "Review is closed."
    else:
        try:
            validate_files(r, files)
            check(all(d.locked for d in files), "Wait for resubmission.")
            check(accepted == len(mandatory), "Accept all mandatory files first.")
        except HTTPException as exc:
            reason = exc.detail
    return {
        "reviewing": reviewing,
        "can_start": authorized and s.status in ("SUBMITTED", "RESUBMITTED"),
        "can_approve": not reason,
        "approval_reason": reason,
        "actions": actions,
        "security": "submissions.security" in permissions,
        "required": len(mandatory) + missing,
        "accepted": accepted,
        "pending": missing + sum(d.decision == "PENDING" for d in mandatory),
        "replacements": sum(d.decision == "REPLACEMENT_REQUIRED" for d in files),
    }


def eligibility(db, r, s, files):
    if s.status not in ("DRAFT", "CORRECTION_REQUESTED"):
        return {
            "eligible": False,
            "message": "Application submitted successfully."
            if s.status in PENDING
            else s.status.title(),
        }
    try:
        writable(db, r, s)
        check(
            not any(d.decision == "REPLACEMENT_REQUIRED" for d in files),
            "Replace the requested document before submitting.",
        )
        check(
            not any(d.processing_status == "PENDING" for d in files),
            "Document security screening is still in progress.",
        )
        check(
            not any(d.security == "REVIEW" for d in files),
            "Awaiting security review. Wait for clearance or replace the flagged file.",
        )
        validate_files(r, files)
    except HTTPException as exc:
        return {"eligible": False, "message": exc.detail}
    manual = any(
        d.classification_status in ("UNCERTAIN", "MISMATCH", "UNAVAILABLE")
        for d in files
    )
    return {
        "eligible": True,
        "manual": manual,
        "message": "Ready for submission with manual document verification."
        if manual
        else "Ready for submission.",
    }


def file_data(d, staff_view=None, *, peers=None, requirements=None):
    peer = peers.get(d.id) if peers else None
    report = duplicate_report(d, peer) if peers is not None else d.security_report
    # A finalized submission keeps its original approval-time report.
    # Show later advisory identification separately from the decision record.
    if report and d.scan.get("updated_identification"):
        report = {**report, "classification": {**d.scan["updated_identification"], "after_approval": True}}
    validation = applicant_view(report)
    if validation and peer:
        validation["duplicate_requirement"] = requirements[peer.requirement]["name"]
    result = {
        "validation": validation,
        "refresh_type": matching.eligible(d)
        and not classification_current(report["classification"]),
        "id": d.id,
        "requirement": d.requirement,
        "slot": d.slot,
        "version": d.version,
        "filename": d.filename,
        "size": d.size,
        "type": MIME[extension(d.filename)],
        "security": d.security,
        "decision": d.decision,
        "feedback": d.feedback,
        "current": d.current,
        "locked": d.locked,
        "created": d.created_at,
    }
    if staff_view:
        result.update(
            report=report_view(report, staff_view, history=True),
            model=d.scan.get("model_version"),
            risk=d.scan.get("risk_level"),
        )
    return result


def summary(s, r, t, u, assigned):
    return {
        "id": s.id,
        "code": code(s),
        "request": r.title,
        "organization": t.name,
        "name": u.full_name,
        "email": u.email,
        "user": u.id,
        "reviewer": assigned,
        "status": s.status,
        "revision": s.revision,
        "version": s.version,
        "submitted": s.submitted,
        "updated": s.updated,
        "due": s.correction_due,
    }


def detail(db, r, s, a=None):
    t = db.get(Tenant, r.tenant_id)
    assigned = db.get(User, s.reviewer) if s.reviewer else None
    data = summary(
        s, r, t, db.get(User, s.applicant), assigned.full_name if assigned else None
    )
    files = db.query(File).filter_by(submission_id=s.id)
    if a:
        files = files.filter(File.locked)
    else:
        files = files.filter(or_(File.current, File.locked))
    spec = request_data(r, t)
    if s.requirement_snapshot is not None:
        spec["requirements"] = s.requirement_snapshot
    files = files.order_by(File.id).all()
    active = [d for d in files if d.current]
    peers = duplicate_peers(active)
    if a:
        data["review"] = review_policy(r, s, active, a)
    else:
        data["eligibility"] = eligibility(db, r, s, active)
    data.update(
        spec=spec,
        phone=s.phone,
        message=s.message,
        files=[
            file_data(d, a, peers=peers, requirements=spec["requirements"])
            for d in files
        ],
        history=[
            dict(
                id=e.id,
                reviewer=name
                if e.attachment_id and (e.feedback or e.confirmed_type)
                else None,
                confirmed_type=e.confirmed_type,
                action=e.action,
                feedback=e.feedback,
                status=e.status,
                at=e.created_at,
                file=e.attachment_id,
                **({"notes": e.notes, "actor": e.actor} if a else {}),
            )
            for e, name in db.query(Event, User.full_name)
            .join(User, User.id == Event.actor)
            .filter(Event.submission_id == s.id)
            .order_by(Event.id)
            if (not a or not e.action.startswith(("document_", "screening_", "save")))
            and (a or e.action != "assign" and (e.action != "feedback" or e.feedback))
        ],
    )
    if a and "submissions.assign" in PERMISSIONS[a.membership.role]:
        data["reviewers"] = [
            {"id": u.id, "name": u.full_name}
            for u in reviewers(db, t)
            if u.id != s.applicant
        ]
    return data


@router.get("/mine/{sid}", response_model=views.ApplicantDetail)
def mine(sid: int, db: DB, user: Actor):
    return detail(db, *applicant(db, user, sid))


@router.get(ORG + "/incoming/{sid}", response_model=views.ReviewerDetail)
def inspect(
    sid: int,
    db: DB,
    a: Annotated[OrganizationAccess, Depends(permitted("submissions.read"))],
):
    return detail(db, *incoming(db, a, sid), a)


def extracted(d):
    path = found(resolve_storage_path(d.storage_key))
    from app.services.extraction_service import extract_text_from_file
    from app.services.screening_service import _extraction

    with _extraction:
        result = extract_text_from_file(path)
    check(result.extraction_status == "completed", "Cannot inspect this file.")
    return {"text": "\n".join(p["text"] for p in result.pages)}


def download(db, s, fid, staff_view=False, text_only=False):
    d = found(db.query(File).filter_by(id=fid, submission_id=s.id).first())
    check(
        cleared(d) and (d.locked or (not staff_view and d.current)),
        "File restricted.",
        403,
    )
    if text_only:
        return extracted(d)
    return FileResponse(
        found(resolve_storage_path(d.storage_key)),
        filename=d.filename,
        media_type=MIME[extension(d.filename)],
        headers={"Content-Security-Policy": "sandbox; default-src 'none'"},
    )


@router.get("/mine/{sid}/files/{fid}")
def own_file(sid: int, fid: int, db: DB, user: Actor, text_only: bool = False):
    return download(db, applicant(db, user, sid)[1], fid, text_only=text_only)


@router.get(ORG + "/incoming/{sid}/files/{fid}")
def org_file(
    sid: int,
    fid: int,
    db: DB,
    a: Annotated[
        OrganizationAccess, Depends(permitted("submission_documents.download"))
    ],
    text_only: bool = False,
):
    if text_only:
        authorize(a, "submission_documents.preview")
    return download(db, incoming(db, a, sid)[1], fid, True, text_only)


def restricted(db, a):
    return (
        db.query(File)
        .join(S, S.id == File.submission_id)
        .join(R, R.id == S.request_id)
        .filter(
            R.tenant_id == a.tenant.id,
            File.current,
            File.security == "REVIEW",
            File.security_decision == "MANUAL_SECURITY_REVIEW",
            S.applicant != a.user.id,
            S.status.in_(["DRAFT", "CORRECTION_REQUESTED", *PENDING]),
        )
    )


@router.get(ORG + "/security")
def queue(
    db: DB,
    a: Annotated[OrganizationAccess, Depends(permitted("submissions.security"))],
    page: Page = 1,
):
    q = restricted(db, a)
    return {
        "total": q.count(),
        "size": SIZE,
        "items": [
            file_data(d, a)
            for d in q.order_by(File.id).offset((page - 1) * SIZE).limit(SIZE)
        ],
    }


@router.get(ORG + "/security/{fid}")
def security_text(
    fid: int,
    db: DB,
    a: Annotated[OrganizationAccess, Depends(permitted("submissions.security"))],
):
    d = found(restricted(db, a).filter(File.id == fid).first())
    preview = extracted(d)
    audit(
        db,
        db.get(R, db.get(S, d.submission_id).request_id),
        a.user,
        "security_inspection",
        db.get(S, d.submission_id),
    )
    db.commit()
    return preview


@router.post(ORG + "/security/{fid}/{decision}")
def clear(
    fid: int,
    decision: Literal["clear", "block"],
    db: DB,
    a: Annotated[OrganizationAccess, Depends(permitted("submissions.security"))],
):
    d = found(restricted(db, a).filter(File.id == fid).with_for_update().first())
    s = db.get(S, d.submission_id)

    req = db.get(R, s.request_id).spec["requirements"][d.requirement]
    old = d.security_report["classification"]
    revised = (
        matching.match(old, req.get("expected_type"))
        if classification_current(old)
        else old
    )
    reviewed = decide(
        {**d.security_report, "classification": revised, "review": decision}
    )
    d.classification_status = revised["match_status"]
    check(
        decision != "clear" or reviewed["submission_eligible"],
        "Mandatory checks incomplete.",
    )
    d.security_report = reviewed
    d.security_decision = reviewed["final_decision"]
    d.security = "CLEARED" if decision == "clear" else "SUSPICIOUS"
    event(db, db.get(R, s.request_id), s, a.user, "security_" + decision, file=d)
    notify(
        db, s.applicant, "Security decision: " + d.security, f"/my-submissions/{s.id}"
    )
    db.commit()
    return {"ok": True}


def latest_locked():
    # A correction in progress must not expose the replacement draft to the organization.
    return (
        select(func.max(File.id))
        .where(File.locked)
        .group_by(File.submission_id, File.slot)
    )


def submission_page(db, f, scope):
    reviewer = aliased(User)
    q = (
        db.query(S, R, Tenant, User, reviewer.full_name)
        .join(R, R.id == S.request_id)
        .join(Tenant, Tenant.id == R.tenant_id)
        .join(User, User.id == S.applicant)
        .outerjoin(reviewer, reviewer.id == S.reviewer)
        .filter(scope)
    )
    if f.q:
        q = q.filter(
            or_(
                User.full_name.icontains(f.q),
                User.email.icontains(f.q),
                R.title.icontains(f.q),
                Tenant.name.icontains(f.q),
                S.id == int(f.q[1:] or 0)
                if f.q[:1].upper() == "S" and f.q[1:].isdecimal() and len(f.q) < 12
                else False,
            )
        )
    if f.status:
        q = q.filter(S.status.in_(PENDING) if f.status == "PENDING" else S.status == f.status)
    if f.request:
        q = q.filter(
            R.id == int(f.request)
            if f.request.isdecimal() and len(f.request) < 11
            else R.title.icontains(f.request)
        )
    if f.reviewer:
        q = q.filter(reviewer.full_name.icontains(f.reviewer))
    if f.security:
        q = q.filter(
            S.id.in_(
                select(File.submission_id).where(
                    File.id.in_(latest_locked()), File.security == f.security
                )
            )
        )
    if f.after:
        q = q.filter(S.submitted >= f.after)
    if f.before:
        q = q.filter(S.submitted <= f.before)
    order = {
        "oldest": S.submitted,
        "name": User.full_name,
        "submitted": S.submitted.desc().nullslast(),
    }.get(f.sort, S.updated.desc())
    rows = q.order_by(order, S.id.desc()).offset((f.page - 1) * SIZE).limit(SIZE).all()
    if not rows and f.page == 1:
        return {"total": 0, "size": SIZE, "items": []}
    statuses = {}
    for sid, sec in db.query(File.submission_id, File.security).filter(
        File.submission_id.in_([row[0].id for row in rows]),
        File.id.in_(latest_locked()),
    ):
        statuses.setdefault(sid, []).append(sec)
    return {
        "total": q.count(),
        "size": SIZE,
        "items": [
            dict(**summary(*row), security=statuses.get(row[0].id, [])) for row in rows
        ],
    }


@router.get("/mine", response_model=views.SubmissionPage)
def applications(db: DB, user: Actor, f: Annotated[Filters, Query()]):
    return submission_page(db, f, S.applicant == user.id)


@router.get(ORG + "/incoming", response_model=views.SubmissionPage)
def inbox(
    db: DB,
    f: Annotated[Filters, Query()],
    a: Annotated[OrganizationAccess, Depends(permitted("submissions.read"))],
):
    return submission_page(
        db, f, (R.tenant_id == a.tenant.id) & S.submitted.isnot(None)
    )


def metrics(db, user, a=None):
    stats = {}
    deadlines = []
    recent = []
    permissions = PERMISSIONS[a.membership.role] if a else set()
    if a and "requests.read" in permissions:
        q = db.query(R).filter_by(tenant_id=a.tenant.id)
        counts = dict(
            q.with_entities(effective().label("lifecycle"), func.count())
            .group_by("lifecycle")
            .all()
        )
        stats.update(
            requests=sum(counts.values()),
            open=counts.get("OPEN", 0),
            draft_requests=counts.get("DRAFT", 0),
            closed=counts.get("CLOSED", 0),
        )
        deadlines = [
            {"title": title, "at": due, "to": f"/organization/requests/{rid}"}
            for rid, title, due in q.with_entities(R.id, R.title, R.deadline)
            .filter(effective() == "OPEN", R.deadline > now())
            .order_by(R.deadline, R.id).limit(4)
        ]
        recent.extend(
            {
                "title": r.title or code(r),
                "status": state(r),
                "at": r.updated,
                "to": f"/organization/requests/{r.id}",
            }
            for r in q.order_by(R.updated.desc()).limit(3)
        )
    if not a:
        stats.update(available=discover(db).count(), invited=discover(db, user).count())
    if not a or "submissions.read" in permissions:
        q = db.query(S).join(R, R.id == S.request_id)
        q = (
            q.filter(R.tenant_id == a.tenant.id, S.submitted.isnot(None))
            if a
            else q.filter(S.applicant == user.id)
        )
        counts = dict(q.with_entities(S.status, func.count()).group_by(S.status).all())
        stats.update(
            total=sum(counts.values()),
            **{
                k.lower(): counts.get(k, 0)
                for k in (*PENDING, "CORRECTION_REQUESTED", "APPROVED", "REJECTED")
            },
        )
        if a:
            stats["pending_reviews"] = sum(counts.get(k, 0) for k in PENDING)
            if "submissions.security" in permissions:
                stats["security_review"] = restricted(db, a).count()
        else:
            stats["draft"] = counts.get("DRAFT", 0)
            due = func.coalesce(S.correction_due, R.deadline)
            deadlines = [
                {"title": title, "at": at, "to": f"/my-submissions/{sid}", "status": status}
                for sid, title, at, status in q.with_entities(S.id, R.title, due, S.status)
                .filter(S.status.in_(["DRAFT", "CORRECTION_REQUESTED"]), due > now())
                .order_by(due, S.id).limit(4)
            ]
        for s, title in q.with_entities(S, R.title).order_by(S.updated.desc()).limit(4):
            recent.append(
                {
                    "title": code(s) + " · " + title,
                    "status": s.status,
                    "at": s.updated,
                    "to": (
                        "/organization/incoming/"
                        if a and s.applicant != user.id
                        else "/my-submissions/"
                    )
                    + str(s.id),
                }
            )
    return {
        "stats": stats,
        "deadlines": deadlines,
        "recent": sorted(recent, key=lambda x: x["at"], reverse=True),
    }


@router.get("/stats")
def personal_stats(db: DB, user: Actor):
    return metrics(db, user)


@router.get(ORG + "/stats")
def org_stats(
    db: DB, a: Annotated[OrganizationAccess, Depends(require_organization_membership)]
):
    return metrics(db, a.user, a)


@router.get("/notifications")
def notifications(db: DB, user: Actor, page: Page = 1):
    q = db.query(Notification).filter_by(user_id=user.id)
    total, unread = q.with_entities(
        func.count(), func.count().filter(Notification.read_at.is_(None))
    ).one()
    return {
        "total": total,
        "size": SIZE,
        "unread": unread,
        "items": [
            {
                "id": n.id,
                "message": n.message,
                "link": n.link,
                "read": n.read_at,
                "at": n.created_at,
            }
            for n in q.order_by(Notification.created_at.desc(), Notification.id)
            .offset((page - 1) * SIZE)
            .limit(SIZE)
        ],
    }


@router.post("/notifications/read")
def read(db: DB, user: Actor, nid: UUID | None = None):
    q = db.query(Notification).filter_by(user_id=user.id, read_at=None)
    if nid:
        q = q.filter_by(id=nid)
    q.update({"read_at": now()})
    db.commit()
    return {"ok": True}


@router.post("/mine/{sid}/files/{fid}/rescan")
def retry_file(sid: int, fid: int, db: DB, user: Actor):
    from app.services.screening_service import rescreen

    r, s = applicant(db, user, sid)
    writable(db, r, s)
    d = found(
        db.query(File)
        .filter_by(id=fid, submission_id=sid, current=True, locked=False)
        .first()
    )
    check(
        not d.security_report or d.processing_status in ("PENDING", "FAILED"),
        "Replace this file instead.",
    )
    version, uid = s.version, user.id
    report = {
        "purpose": "external",
        "expected_type": r.spec["requirements"][d.requirement].get("expected_type"),
    }
    stamp = d.screened_at
    scan, _ = rescreen(db, d, report, uid)
    r, s = applicant(db, user, sid, True)
    writable(db, r, s)
    fresh(s, version)
    d = found(
        db.query(File)
        .filter_by(id=fid, submission_id=sid, current=True, locked=False)
        .first()
    )
    db.refresh(d, with_for_update=True)
    check(d.screened_at == stamp and d.current, "File changed during screening.")
    check(
        report["expected_type"]
        == r.spec["requirements"][d.requirement].get("expected_type"),
        "Requirement changed. Refresh first.",
    )
    scan.pop("suspicious_chunks", None)
    report["duplicate"] = (
        "APPLICATION" if fid in duplicate_peers(current(db, s)) else "NONE"
    )
    persist(d, report)
    d.scan = scan
    d.security = exchange_status(scan, report)
    event(
        db,
        r,
        s,
        user,
        "malware_incident"
        if d.security_decision == "QUARANTINE"
        else "screening_retry",
        file=d,
    )
    if d.security == "REVIEW":
        staff(db, r, s, "Security review required", True)
    db.commit()
    return applicant_view(report)


@router.post(ORG + "/incoming/{sid}/files/{fid}/rescan")
def retry_incoming(
    sid: int,
    fid: int,
    request: Request,
    db: DB,
    a: Annotated[OrganizationAccess, Depends(permitted("submissions.security"))],
):
    """Upgrade legacy locked files without altering submitted bytes or business decisions."""
    from app.services.screening_service import rescreen

    r, s = incoming(db, a, sid)
    d = found(
        db.query(File)
        .filter_by(id=fid, submission_id=sid, current=True, locked=True)
        .first()
    )
    check(
        s.status in PENDING
        and (
            not d.security_report
            or d.processing_status in ("PENDING", "FAILED")
            or d.security_report["sentinel"].get("model_version") != VERSION
        )
    )
    uid, org, version = a.user.id, a.tenant.organization_id, s.version
    report = {
        "purpose": "external",
        "expected_type": r.spec["requirements"][d.requirement].get("expected_type"),
    }
    stamp = d.screened_at
    scan, _ = rescreen(db, d, report, uid)
    a = permitted("submissions.security")(
        require_organization_membership(org, request, a.user, db)
    )
    r, s = incoming(db, a, sid)
    fresh(s, version)
    check(s.status in PENDING)
    d = found(
        db.query(File)
        .filter_by(id=fid, submission_id=sid, current=True, locked=True)
        .first()
    )
    db.refresh(d, with_for_update=True)
    check(d.screened_at == stamp and d.current, "File changed during screening.")
    check(
        report["expected_type"]
        == r.spec["requirements"][d.requirement].get("expected_type"),
        "Requirement changed. Refresh first.",
    )
    scan.pop("suspicious_chunks", None)
    report["duplicate"] = (
        "APPLICATION" if fid in duplicate_peers(current(db, s)) else "NONE"
    )
    persist(d, report)
    d.scan = scan
    d.security = exchange_status(scan, report)
    event(
        db,
        r,
        s,
        a.user,
        "malware_incident"
        if d.security_decision == "QUARANTINE"
        else "screening_retry",
        file=d,
    )
    db.commit()
    return report


class TypeChange(Body):
    expected_type: ExpectedType
    previous: ExpectedType | None


@router.put(ORG + "/requests/{rid}/requirements/{index}/type")
def change_type(
    rid: int,
    index: int,
    body: TypeChange,
    db: DB,
    a: Annotated[OrganizationAccess, Depends(permitted("requests.update"))],
):
    check(
        a.membership.role == "owner",
        "Only the owner may change published matching rules.",
        403,
    )
    r = owned(db, a, rid)
    check(r.status in ("OPEN", "PAUSED"))
    check(0 <= index < len(r.spec["requirements"]), "Requirement unavailable.", 404)
    check(
        r.spec["requirements"][index].get("expected_type") == body.previous,
        "Request changed. Refresh first.",
    )
    matching.correct(db, r, index, body.expected_type, a.user.id)
    db.commit()
    return {"ok": True}


def refresh_type(db, sid, fid, user, organization=None, request=None):
    def target(access):
        r, s = incoming(db, access, sid) if access else applicant(db, user, sid, True)
        check(
            s.status not in matching.FINAL or (access and s.status == "APPROVED"),
            "This submission is finalized.",
        )
        file = found(
            db.query(File).filter_by(submission_id=sid, id=fid, current=True).first()
        )
        check(not access or file.locked, "File unavailable.", 403)
        check(matching.eligible(file), "Complete security checks first.")
        requirements = s.requirement_snapshot or r.spec["requirements"]
        return r, s, file, requirements[file.requirement].get("expected_type")

    r, s, file, expected = target(organization)
    stamp = (s.version, s.status, file.screened_at, file.checksum_sha256, expected)
    org = organization.tenant.organization_id if organization else None
    result = matching.recompute(db, file, expected)
    if org:
        organization = permitted("submissions.review")(
            require_organization_membership(org, request, user, db)
        )
    r, s, file, expected = target(organization)
    check(
        user.is_active
        and stamp
        == (s.version, s.status, file.screened_at, file.checksum_sha256, expected),
        "File changed. Refresh first.",
    )
    if s.status == "APPROVED":
        file.scan = {**file.scan, "updated_identification": result}
    else:
        matching.replace_result(file, result)
    audit(db, r, user, "classification_refreshed", s)
    db.commit()
    return {"ok": True}


@router.post("/mine/{sid}/files/{fid}/reclassify")
def refresh_own(sid: int, fid: int, db: DB, user: Actor):
    return refresh_type(db, sid, fid, user)


@router.post(ORG + "/incoming/{sid}/files/{fid}/reclassify")
def refresh_review(
    sid: int,
    fid: int,
    request: Request,
    db: DB,
    a: Annotated[OrganizationAccess, Depends(permitted("submissions.review"))],
):
    return refresh_type(db, sid, fid, a.user, a, request)

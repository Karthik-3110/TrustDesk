"""Organization verification. Callers lock the application before transitions."""

import hashlib
import hmac
import logging
import os
import re
import secrets
import smtplib
import ssl
import unicodedata
from datetime import UTC, datetime, timedelta
from difflib import SequenceMatcher
from email.message import EmailMessage
from typing import Literal

import dns.resolver
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, EmailStr, field_validator, model_validator
from sqlalchemy import text

from app.db.models import Challenge, Membership, Notification, Tenant, User
from app.db.models import OrganizationRequest as Application
from app.services.audit_service import record_audit_event
from app.services.publishing_service import normalize_website_url

logger = logging.getLogger("trustdesk.trust")

PERSONAL = {"gmail", "googlemail", "outlook", "hotmail", "live", "msn", "yahoo", "ymail", "icloud", "me", "proton", "protonmail", "aol", "gmx", "mail", "rediffmail", "zoho"}
TYPES = (
    "Private company",
    "Public company",
    "LLP",
    "Educational institution",
    "Startup",
    "NGO",
    "Other registered organization",
)
PATTERNS = {
    "CIN": r"[LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}",
    "LLPIN": r"[A-Z]{3}-\d{4}",
    "GSTIN": r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[A-Z0-9]",
}
REVIEW = {"legal_review_pending", "authorization_review_pending", "under_review"}


def now():
    return datetime.now(UTC)


class Identity(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True, str_min_length=1, str_max_length=150, extra="forbid"
    )
    legal_name: str
    display_name: str
    organization_type: str
    industry: str
    country: str
    address: str
    description: str
    website: str | None = None
    logo_url: str | None = None
    domain: str | None = None
    contact_email: EmailStr
    phone: str | None = None
    identifier_type: Literal["CIN", "LLPIN", "GSTIN", "Affiliation", "Other", "Not applicable"] | None = None
    identifier: str | None = None
    applicant: str
    email: EmailStr
    designation: str
    relationship: str | None = None

    @field_validator("website", "logo_url", mode="before")
    @classmethod
    def check_website(cls, value):
        if value is None:
            return None
        return normalize_website_url(str(value))

    @model_validator(mode="after")
    def validate_claims(self):
        if (
            self.organization_type not in TYPES
            or len(self.industry) > 100
            or len(self.designation) > 100
            or len(self.phone or "") > 40
        ):
            raise ValueError("Check type, industry, phone and designation lengths.")
        self.country = self.country.upper()
        if self.country == "INDIA":
            self.country = "IN"
        if not re.fullmatch("[A-Z]{2}", self.country):
            raise ValueError("Use a two-letter country code (for example IN or US).")
        if self.domain:
            self.domain = self.domain.lower().rstrip(".")
            if not re.fullmatch(
                r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", self.domain
            ):
                raise ValueError("Enter a valid domain name (for example example.com) or leave it blank.")
        if self.identifier:
            self.identifier = self.identifier.upper()
        return self


def require(condition, msg="Invalid application transition."):
    if not condition:
        raise HTTPException(409, msg)


def event(db, r, actor, action, stage=None, note=""):
    if stage:
        r.stage = stage
    r.history = [
        *r.history,
        {
            "at": now().isoformat(),
            "actor": actor or "platform_admin:1",
            "action": action,
            "stage": r.stage,
            "note": note,
        },
    ]
    if not actor and action != "evidence_access":
        db.add(
            Notification(
                user_id=r.requested_by_user_id,
                message=f"{r.organization_name} / {r.stage.replace('_', ' ')}",
            )
        )
    record_audit_event(
        db,
        tenant_id=r.target_id or r.approved_tenant_id,
        actor_user_id=actor,
        action="application." + action,
        entity_type="organization_request",
        entity_id=str(r.id),
        details={"stage": r.stage},
    )


def normalize(s):
    return "".join(c for c in unicodedata.normalize("NFKC", s or "").casefold() if c.isalnum())


def comparison_rows(db):
    # Reuse only within the current response. No cross-request or tenant cache.
    applications = db.query(
        Application.id, Application.approved_tenant_id, Application.application
    ).filter(
        Application.status.in_(["pending", "approved"]),
        Application.stage.in_(REVIEW | {"approved", "ready"}),
    )
    return applications.all(), db.query(Tenant.id, Tenant.name).all()


def flags(db, r, comparisons=None):
    """
    Informational duplicate warnings for Superadmin review only.
    Never blocks approval and ignores common email providers, industries,
    shared addresses, missing registration numbers, and empty domains.
    """
    a = r.application or {}
    warnings = set()
    legal_name = a.get("legal_name") or r.organization_name
    applications, tenants = comparisons or comparison_rows(db)
    for row in applications:
        if row.id == r.id:
            continue
        if r.target_id and row.approved_tenant_id == r.target_id:
            continue
        other = row.application or {}
        if (
            a.get("identifier")
            and a.get("country") == other.get("country")
            and normalize(a["identifier"]) == normalize(other.get("identifier"))
        ):
            warnings.add("A similar organization already exists (matching registration number). Please review before approving.")
        if (
            legal_name
            and other.get("legal_name")
            and SequenceMatcher(
                None, normalize(legal_name), normalize(other.get("legal_name"))
            ).ratio()
            >= 0.88
        ):
            warnings.add("A similar organization already exists. Please review the organization details before approving.")
    for org in tenants:
        if org.id == r.target_id:
            continue
        if (
            legal_name
            and SequenceMatcher(None, normalize(org.name), normalize(legal_name)).ratio() >= 0.88
        ):
            warnings.add("A similar organization already exists. Please review the organization details before approving.")
    return sorted(warnings)


def approval_blockers(db, r, notes=None) -> list[dict]:
    """
    Simplified manual Superadmin approval eligibility evaluator.
    Only checks true essentials: submitted status, active applicant account,
    verified email OTP (for new applications), required org info, and active
    ownership when reverifying an existing organization.
    """
    blockers: list[dict] = []
    if r.status != "pending":
        blockers.append(
            {
                "code": "not_pending",
                "field": "status",
                "message": f"Application has already been {r.status}.",
                "next_action": "Refresh the application list.",
                "resolver_role": "superadmin",
            }
        )
    if r.stage not in REVIEW | {"legacy"}:
        blockers.append(
            {
                "code": "not_submitted",
                "field": "stage",
                "message": "Application has not been submitted for review yet.",
                "next_action": "Wait for the applicant to complete email verification and submit.",
                "resolver_role": "applicant",
            }
        )
    owner = db.get(User, r.requested_by_user_id)
    if not owner or not owner.is_active:
        blockers.append(
            {
                "code": "applicant_inactive",
                "field": "requested_by_user_id",
                "message": "Applicant account is not active.",
                "next_action": "Restore or confirm the applicant account before approval.",
                "resolver_role": "superadmin",
            }
        )
    if r.stage != "legacy" and not r.checks.get("email"):
        blockers.append(
            {
                "code": "missing_email_check",
                "field": "email",
                "message": "Applicant email OTP verification is not complete.",
                "next_action": "Applicant must verify their email using the 4-digit OTP.",
                "resolver_role": "applicant",
            }
        )
    if not (r.organization_name or "").strip() or not (r.official_email or "").strip():
        blockers.append(
            {
                "code": "missing_org_info",
                "field": "organization_name",
                "message": "Required organization details are missing.",
                "next_action": "Request the missing organization information from the applicant.",
                "resolver_role": "applicant",
            }
        )
    if r.target_id:
        tenant = db.query(Tenant).filter_by(id=r.target_id, status="active").first()
        has_owner = (
            tenant
            and db.query(Membership)
            .filter_by(
                tenant_id=r.target_id,
                user_id=r.requested_by_user_id,
                role="owner",
                status="active",
            )
            .first()
        )
        if not has_owner:
            blockers.append(
                {
                    "code": "active_ownership_required",
                    "field": "target_id",
                    "message": "Active ownership of the target organization is required.",
                    "next_action": "Confirm the applicant is an active owner before approving reverification.",
                    "resolver_role": "superadmin",
                }
            )
    return blockers


def eligible(db, r, notes):
    db.execute(text("SELECT pg_advisory_xact_lock(694201)"))
    blockers = approval_blockers(db, r, notes=notes if notes is not None else "")
    if blockers:
        raise HTTPException(
            409,
            " ".join(b["message"] for b in blockers),
        )
    if r.target_id:
        tenant = db.query(Tenant).filter_by(id=r.target_id, status="active").with_for_update().first()
        require(tenant, "Active ownership required.")
        return tenant


def _otp_secret() -> bytes:
    """Server-only HMAC secret for 4-digit application email OTP digests."""
    for env_key in ("TRUST_OTP_SECRET", "SUPERADMIN_SETUP_KEY", "POSTGRES_PASSWORD"):
        val = (os.getenv(env_key) or "").strip()
        if val:
            return hashlib.sha256(f"trustdesk-otp:{val}".encode()).digest()
    # Last-resort process-scoped key (still HMAC, never plain fast hash of 4 digits)
    return _PROCESS_OTP_SECRET


_PROCESS_OTP_SECRET = secrets.token_bytes(32)


def _otp_digest(request_id, recipient: str, code: str) -> str:
    msg = f"{request_id}:{recipient.lower()}:email_verification:{code}".encode()
    return hmac.new(_otp_secret(), msg, hashlib.sha256).hexdigest()


def _mask_email(address: str) -> str:
    local, _, domain = address.partition("@")
    if not domain:
        return "***"
    prefix = local[:2] if len(local) > 2 else local[:1]
    return f"{prefix}***@{domain}"


def send_code(address, code):
    plain_body = (
        "Your TrustDesk verification code is\n\n"
        f"{code}\n\n"
        "This code expires in 10 minutes.\n"
        "Never share this code with anyone.\n\n"
        "TrustDesk Team"
    )
    html_body = (
        "<p>Your TrustDesk verification code is</p>"
        f'<p style="font-size:24px;font-weight:700;letter-spacing:0.25em;">{code}</p>'
        "<p>This code expires in 10 minutes.<br>Never share this code with anyone.</p>"
        "<p>TrustDesk Team</p>"
    )
    send_mail(address, "TrustDesk - Email Verification", plain_body, html_body)


def send_mail(address, subject, body, html=None):
    host, user, password, sender = [
        (os.getenv("TRUST_SMTP_" + key) or "").strip()
        for key in ("HOST", "USER", "PASSWORD", "FROM")
    ]
    if not all((host, user, password, sender)):
        logger.error("SMTP is missing required configuration.")
        raise HTTPException(
            503,
            "Email verification is temporarily unavailable. Please try again later or contact support.",
        )

    use_starttls = os.getenv("TRUST_SMTP_STARTTLS", "true").strip().lower() == "true"
    use_ssl = os.getenv("TRUST_SMTP_SSL", "false").strip().lower() == "true"
    if use_starttls and use_ssl:
        logger.error("Incompatible SMTP settings: both STARTTLS and SSL are enabled.")
        raise HTTPException(
            503,
            "Email verification is temporarily unavailable. Please try again later or contact support.",
        )

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = address
    msg.set_content(body)
    if html:
        msg.add_alternative(html, subtype="html")

    try:
        port = int(os.getenv("TRUST_SMTP_PORT", "465" if use_ssl else "587"))
        if use_ssl:
            with smtplib.SMTP_SSL(host, port, timeout=10, context=ssl.create_default_context()) as smtp:
                smtp.login(user, password)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=10) as smtp:
                if use_starttls:
                    smtp.starttls(context=ssl.create_default_context())
                smtp.login(user, password)
                smtp.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        logger.error("SMTP authentication failed while sending verification email.")
        raise HTTPException(
            503,
            "We could not send the verification email. Please try again.",
        ) from None
    except (ValueError, OSError, smtplib.SMTPException) as exc:
        logger.error("SMTP delivery failed (%s).", type(exc).__name__)
        raise HTTPException(
            503,
            "We could not send the verification email. Please try again.",
        ) from None


def issue(db, r, kind):
    require(r.stage == kind + "_pending")
    target = r.application["email" if kind == "email" else "domain"].lower()
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"), {"key": target})
    recent = (
        db.query(Challenge)
        .filter_by(recipient=target, kind=kind)
        .filter(Challenge.created_at > now() - timedelta(hours=1))
        .order_by(Challenge.created_at.desc())
        .all()
    )
    if len(recent) >= 6:
        raise HTTPException(429, "Too many attempts. Please wait before trying again.")
    if recent and recent[0].created_at > now() - timedelta(seconds=60):
        wait = max(1, int(60 - (now() - recent[0].created_at).total_seconds()))
        raise HTTPException(429, f"Please wait {wait} seconds before requesting a new code.")

    if kind == "email":
        value = f"{secrets.randbelow(10000):04d}"
        digest = _otp_digest(r.id, target, value)
        # Deliver email BEFORE retiring any previously working code or storing the new one
        try:
            send_code(target, value)
        except HTTPException:
            event(db, r, r.requested_by_user_id, "delivery_failed")
            db.commit()
            raise
    else:
        value = "trustdesk-verification=" + secrets.token_urlsafe(32)
        digest = hashlib.sha256(value.encode()).hexdigest()

    db.query(Challenge).filter_by(request_id=r.id, kind=kind).update({"used": True})
    expiry = now() + timedelta(minutes=10 if kind == "email" else 1440)
    db.add(
        Challenge(
            request_id=r.id,
            kind=kind,
            recipient=target,
            digest=digest,
            expires_at=expiry,
        )
    )
    event(db, r, r.requested_by_user_id, kind + "_issued")
    db.commit()
    return {
        "expires_at": expiry,
        "masked_recipient": _mask_email(target) if kind == "email" else target,
        "resend_after_seconds": 60,
        **({"txt": value, "name": "_trustdesk-verification." + target} if kind == "domain" else {}),
    }


def verify(db, r, kind, code):
    require(r.stage == kind + "_pending")
    target = r.application["email" if kind == "email" else "domain"].lower()
    if kind == "email" and not re.fullmatch(r"[0-9]{4}", code):
        raise HTTPException(422, "Enter the 4-digit verification code sent to your email.")

    c = (
        db.query(Challenge)
        .filter_by(request_id=r.id, kind=kind, recipient=target, used=False)
        .with_for_update()
        .first()
    )
    max_attempts = 3 if kind == "email" else 5
    if not c or c.expires_at <= now():
        event(db, r, r.requested_by_user_id, kind + "_failed")
        db.commit()
        raise HTTPException(409, "Your verification code has expired. Request a new code.")
    if c.attempts >= max_attempts:
        event(db, r, r.requested_by_user_id, kind + "_failed")
        db.commit()
        raise HTTPException(429, "Too many attempts. Please wait before trying again.")

    c.attempts += 1
    if kind == "email":
        matched = secrets.compare_digest(_otp_digest(r.id, target, code), c.digest)
    else:
        try:
            records = dns.resolver.resolve(
                "_trustdesk-verification." + c.recipient + ".", "TXT", lifetime=4, search=False
            )
            values = [b"".join(row.strings) for row in records]
        except dns.exception.DNSException:
            values = []
        matched = any(
            secrets.compare_digest(hashlib.sha256(v).hexdigest(), c.digest) for v in values
        )

    if not matched:
        event(db, r, r.requested_by_user_id, kind + "_failed")
        db.commit()
        raise HTTPException(
            422,
            "The verification code is incorrect."
            if kind == "email"
            else "DNS TXT record unavailable. Check propagation and try again.",
        )

    c.used = True
    r.checks = {**r.checks, kind: now().isoformat()}
    event(
        db,
        r,
        r.requested_by_user_id,
        kind + "_verified",
        "ready",
    )
    db.commit()
    return {"stage": r.stage}

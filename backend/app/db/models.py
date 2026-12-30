import uuid

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)

from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


# ==========================================
# 1. USERS
# ==========================================

class User(Base):

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(
        String(20),
        primary_key=True,
        server_default=text("generate_user_code()")
    )

    firebase_uid: Mapped[str] = mapped_column(
        String(128),
        unique=True,
        nullable=False
    )

    full_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )

    email: Mapped[str] = mapped_column(
        String(320),
        unique=True,
        nullable=False
    )

    email_verified: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )


# ==========================================
# 2. PLATFORM ADMINS (INDEPENDENT SINGLETON)
# ==========================================

class PlatformAdmin(Base):

    __tablename__ = "platform_admins"

    __table_args__ = (
        CheckConstraint(
            "id = 1",
            name="ck_platform_admin_singleton"
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=False,
        default=1,
    )

    password_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class PlatformAdminSession(Base):

    __tablename__ = "platform_admin_sessions"

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    token_hash: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        nullable=False,
    )

    csrf_token: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    ip_address: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )

    user_agent: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )


# ==========================================
# 3. TENANTS / ORGANIZATIONS
# ==========================================

class Tenant(Base):
    verification: Mapped[str] = mapped_column(String(30), server_default="legacy")

    __tablename__ = "tenants"

    __table_args__ = (
        CheckConstraint("status IN ('active', 'suspended', 'revoked')", name="ck_tenant_status"),
    )

    id: Mapped[str] = mapped_column(
        String(20),
        primary_key=True,
        server_default=text("generate_tenant_id()")
    )

    organization_id: Mapped[str] = mapped_column(
        String(20),
        unique=True,
        nullable=False,
        server_default=text("generate_organization_id()")
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )

    slug: Mapped[str] = mapped_column(
        String(150),
        unique=True,
        nullable=False
    )

    organization_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    official_email: Mapped[str] = mapped_column(
        String(320),
        nullable=False
    )

    website: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    created_by_user_id: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="active",
        nullable=False
    )

    public_portal_enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False
    )

    public_discoverable: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=text("true"),
        nullable=False
    )

    allow_anonymous_reading: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=text("true"),
        nullable=False
    )

    logo_url: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True
    )

    industry: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )

    public_contact_email: Mapped[str | None] = mapped_column(
        String(320),
        nullable=True
    )

    public_contact_enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("false"),
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )


# ==========================================
# 4. ORGANIZATION REQUESTS
# ==========================================

class OrganizationRequest(Base):
    stage: Mapped[str] = mapped_column(String(50), server_default="legacy", index=True)
    application: Mapped[dict] = mapped_column(JSONB, server_default="{}")
    checks: Mapped[dict] = mapped_column(JSONB, server_default="{}")
    history: Mapped[list] = mapped_column(JSONB, server_default="[]")
    target_id: Mapped[str | None] = mapped_column(ForeignKey("tenants.id"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __tablename__ = "organization_requests"

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'withdrawn')",
            name="ck_organization_request_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    requested_by_user_id: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False
    )

    organization_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )

    organization_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    official_email: Mapped[str] = mapped_column(
        String(320),
        nullable=False
    )

    website: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    contact_person: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True
    )

    contact_email: Mapped[str | None] = mapped_column(
        String(320),
        nullable=True
    )

    contact_number: Mapped[str | None] = mapped_column(
        String(40),
        nullable=True
    )

    designation: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    purpose: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    verification_file_key: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="pending",
        nullable=False
    )

    reviewed_by_user_id: Mapped[str | None] = mapped_column(
        String(20),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True
    )

    approved_tenant_id: Mapped[str | None] = mapped_column(
        String(20),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=True
    )

    review_notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )


# ==========================================
# 5. MEMBERSHIPS
# ==========================================

class Membership(Base):

    __tablename__ = "memberships"

    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", name="uq_membership_tenant_user"),
        CheckConstraint(
            "role IN ('owner', 'admin', 'reviewer', 'member', 'document_manager', 'publisher')",
            name="ck_membership_role",
        ),
        CheckConstraint("status IN ('active', 'suspended')", name="ck_membership_status"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    tenant_id: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False
    )

    user_id: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False
    )

    role: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="active",
        nullable=False
    )

    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )


# ==========================================
# 6. INVITATIONS
# ==========================================

class Invitation(Base):

    __tablename__ = "invitations"

    __table_args__ = (
        CheckConstraint(
            "role IN ('admin', 'reviewer', 'member', 'document_manager', 'publisher')",
            name="ck_invitation_role",
        ),
        CheckConstraint(
            "status IN ('pending', 'accepted', 'rejected', 'expired', 'revoked')",
            name="ck_invitation_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    tenant_id: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False
    )

    invited_email: Mapped[str] = mapped_column(
        String(320),
        nullable=False
    )

    role: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    invited_by_user_id: Mapped[str | None] = mapped_column(
        String(20), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )

    token_hash: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="pending",
        nullable=False
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False
    )

    accepted_by_user_id: Mapped[str | None] = mapped_column(
        String(20),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    accepted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    rejected_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )


# ==========================================
# 7. AUDIT LOG
# ==========================================

class AuditLog(Base):

    __tablename__ = "audit_log"

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    tenant_id: Mapped[str | None] = mapped_column(
        String(20),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=True
    )

    actor_user_id: Mapped[str | None] = mapped_column(
        String(20),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True
    )

    action: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    entity_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    entity_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        default=dict,
        server_default=text("'{}'::jsonb"),
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )


# ==========================================
# 8. DOCUMENTS (SENTINEL SCREENING)
# ==========================================

class Document(Base):

    __tablename__ = "documents"

    origin: Mapped[str] = mapped_column(String(16), server_default="member")
    intended_visibility: Mapped[str] = mapped_column(String(16), server_default="internal")
    archived: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    review_status: Mapped[str | None] = mapped_column(String(16))

    __table_args__ = (
        CheckConstraint(
            "origin = 'member' OR (origin = 'external' AND intended_visibility = 'internal' "
            "AND visibility = 'internal' AND publication_status <> 'published')",
            name="ck_external_private",
        ),
        CheckConstraint(
            "extraction_status IN ('completed', 'empty', 'failed', 'password_protected')",
            name="ck_document_extraction_status"
        ),
        CheckConstraint(
            "scan_status IN ('pending', 'processing', 'safe', 'suspicious', 'requires_review', 'failed')",
            name="ck_document_scan_status"
        ),
        CheckConstraint(
            "risk_level IN ('LOW', 'HIGH', 'REVIEW')",
            name="ck_document_risk_level"
        ),
        CheckConstraint(
            "publication_status IN ('draft', 'awaiting_publication', 'published', 'unpublished', 'internal')",
            name="ck_document_publication_status"
        ),
        CheckConstraint(
            "visibility IN ('internal', 'public_authenticated', 'public_anonymous')",
            name="ck_document_visibility"
        ),
    )

    id: Mapped[str] = mapped_column(
        String(20),
        primary_key=True,
        server_default=text("generate_document_id()")
    )

    tenant_id: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False
    )

    organization_id: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )

    uploaded_by_user_id: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False
    )

    filename: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    content_type: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True
    )

    file_size_bytes: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    extraction_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    page_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False
    )

    chunk_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False
    )

    scan_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    risk_level: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )

    safe_probability: Mapped[float | None] = mapped_column(
        Float,
        nullable=True
    )

    suspicious_probability: Mapped[float | None] = mapped_column(
        Float,
        nullable=True
    )

    model_version: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    screening_summary: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    suspicious_chunks: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        default=list,
        server_default=text("'[]'::jsonb"),
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    scanned_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    publication_status: Mapped[str] = mapped_column(
        String(30),
        default="draft",
        server_default="draft",
        nullable=False
    )

    visibility: Mapped[str] = mapped_column(
        String(30),
        default="internal",
        server_default="internal",
        nullable=False
    )

    allow_public_download: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("false"),
        nullable=False
    )

    public_title: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True
    )

    public_description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    category_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("document_categories.id", ondelete="SET NULL"),
        nullable=True
    )

    tags: Mapped[list[str]] = mapped_column(
        JSONB,
        default=list,
        server_default=text("'[]'::jsonb"),
        nullable=False
    )

    published_by_user_id: Mapped[str | None] = mapped_column(
        String(20),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True
    )

    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    unpublished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    current_version_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True
    )

    storage_key: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )


# ==========================================
# 9. DOCUMENT CATEGORIES
# ==========================================

class DocumentCategory(Base):

    __tablename__ = "document_categories"

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "name",
            name="uq_document_category_tenant_name"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    tenant_id: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False
    )

    name: Mapped[str] = mapped_column(
        String(80),
        nullable=False
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    is_default: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("false"),
        nullable=False
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=text("true"),
        nullable=False
    )

    created_by_user_id: Mapped[str | None] = mapped_column(
        String(20),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )


# ==========================================
# 10. DOCUMENT VERSIONS
# ==========================================

class Screening:
    security_report: Mapped[dict | None] = mapped_column(JSONB)
    security_decision: Mapped[str | None] = mapped_column(String(40), index=True)
    processing_status: Mapped[str | None] = mapped_column(String(24), index=True)
    classification_status: Mapped[str | None] = mapped_column(String(24), index=True)
    screened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class DocumentVersion(Screening, Base):

    __tablename__ = "document_versions"

    request_id: Mapped[UUID | None] = mapped_column(Uuid())

    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "version_number",
            name="uq_document_version_number"
        ),
        CheckConstraint(
            "extraction_status IN ('completed', 'empty', 'failed', 'password_protected')",
            name="ck_doc_version_extraction_status"
        ),
        CheckConstraint(
            "scan_status IN ('pending', 'processing', 'safe', 'suspicious', 'requires_review', 'failed')",
            name="ck_doc_version_scan_status"
        ),
        CheckConstraint(
            "risk_level IN ('LOW', 'HIGH', 'REVIEW')",
            name="ck_doc_version_risk_level"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    document_id: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False
    )

    tenant_id: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False
    )

    version_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    filename: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    content_type: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True
    )

    file_size_bytes: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    checksum_sha256: Mapped[str] = mapped_column(
        String(64), index=True,
        nullable=False
    )

    storage_key: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True
    )

    change_notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    extraction_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    page_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False
    )

    chunk_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False
    )

    scan_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    risk_level: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )

    safe_probability: Mapped[float | None] = mapped_column(
        Float,
        nullable=True
    )

    suspicious_probability: Mapped[float | None] = mapped_column(
        Float,
        nullable=True
    )

    model_version: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    screening_summary: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    suspicious_chunks: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        default=list,
        server_default=text("'[]'::jsonb"),
        nullable=False
    )

    uploaded_by_user_id: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False
    )

    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    approved_by_user_id: Mapped[str | None] = mapped_column(
        String(20),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True
    )

    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    is_current_published: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("false"),
        nullable=False
    )


# ==========================================
# 11. DOCUMENT CHUNKS (FOR STRICTLY SCOPED PUBLIC SEARCH & AI Q&A)
# ==========================================

class DocumentChunk(Base):

    __tablename__ = "document_chunks"

    __table_args__ = (
        UniqueConstraint(
            "version_id",
            "chunk_index",
            name="uq_document_chunk_version_index"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    document_id: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False
    )

    version_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("document_versions.id", ondelete="CASCADE"),
        nullable=False
    )

    tenant_id: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False
    )

    chunk_index: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    page_number: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )

    content: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
Index("ix_platform_admin_sessions_token_hash", PlatformAdminSession.token_hash, unique=True)
Index("ix_docs_workspace", Document.tenant_id, Document.archived, Document.created_at)
Index("ix_docs_submitter", Document.uploaded_by_user_id, Document.origin)
Index("ix_member_access", Membership.user_id, Membership.status)
Index("ix_pending_email", func.lower(Invitation.invited_email), Invitation.status)
Index("uq_upload_request", DocumentVersion.tenant_id, DocumentVersion.uploaded_by_user_id, DocumentVersion.request_id, unique=True)

# Mirror the indexes created by the original Sentinel and public library migrations.
for model, fields in (
    (Document, ["tenant_id"]), (DocumentCategory, ["tenant_id"]),
    (DocumentVersion, ["document_id", "tenant_id"]),
    (DocumentChunk, ["document_id", "tenant_id", "version_id"]),
):
    for field in fields:
        Index(f"ix_{model.__tablename__}_{field}", getattr(model, field))
Index("ix_documents_public_search", Document.publication_status, Document.visibility, Document.scan_status)
Index("ix_document_chunks_fts", func.to_tsvector(text("'english'"), DocumentChunk.content), postgresql_using="gin")


class PlatformSettings(Base):
    __tablename__ = "platform_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    accept_requests: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))


class Challenge(Base):
    __tablename__ = "trust_challenges"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    request_id: Mapped[UUID] = mapped_column(ForeignKey("organization_requests.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10))
    recipient: Mapped[str] = mapped_column(String(320), index=True)
    digest: Mapped[str] = mapped_column(String(64))
    attempts: Mapped[int] = mapped_column(default=0)
    used: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Evidence(Screening, Base):
    checksum_sha256: Mapped[str | None] = mapped_column(String(64), index=True)
    __tablename__ = "trust_evidence"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    request_id: Mapped[UUID] = mapped_column(ForeignKey("organization_requests.id"), index=True)
    name: Mapped[str] = mapped_column(String(240))
    scan: Mapped[str] = mapped_column(String(30))
    storage_key: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OrganizationReport(Base):
    __tablename__ = "organization_reports"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(30))
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    link: Mapped[str | None] = mapped_column(Text)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ExchangeRecord:
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class DocumentRequest(ExchangeRecord, Base):
    __tablename__ = "document_requests"
    __table_args__ = (
        CheckConstraint("status in ('DRAFT','OPEN','PAUSED','CLOSED','ARCHIVED')"),
        CheckConstraint("visibility in ('PUBLIC','PRIVATE')"),
        CheckConstraint("capacity > 0"),
    )
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    creator: Mapped[str] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str] = mapped_column(String(160))
    visibility: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(20), index=True, default="DRAFT")
    start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deadline: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True
    )
    capacity: Mapped[int | None]
    # Ordered requirements and policies freeze on publication.
    spec: Mapped[dict] = mapped_column(JSONB)
    updated: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class RequestInvite(ExchangeRecord, Base):
    __tablename__ = "request_invitations"
    __table_args__ = (UniqueConstraint("request_id", "email"),)
    request_id: Mapped[int] = mapped_column(ForeignKey("document_requests.id"))
    email: Mapped[str] = mapped_column(String(320), index=True)
    digest: Mapped[str] = mapped_column(String(64), unique=True)
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked: Mapped[bool] = mapped_column(default=False)
    delivery: Mapped[str] = mapped_column(String(16))


class Submission(ExchangeRecord, Base):
    requirement_snapshot: Mapped[list | None] = mapped_column(JSONB)
    __tablename__ = "submissions"
    __table_args__ = (
        UniqueConstraint("request_id", "applicant"),
        CheckConstraint(
            "status in ('DRAFT','SUBMITTED','UNDER_REVIEW','CORRECTION_REQUESTED','RESUBMITTED','APPROVED','REJECTED','WITHDRAWN')"
        ),
        CheckConstraint("revision >= 0"),
    )
    request_id: Mapped[int] = mapped_column(
        ForeignKey("document_requests.id"), index=True
    )
    applicant: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    reviewer: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(32), index=True, default="DRAFT")
    revision: Mapped[int] = mapped_column(default=0)
    version: Mapped[int] = mapped_column(default=1)
    message: Mapped[str] = mapped_column(Text, default="")
    phone: Mapped[str] = mapped_column(String(32), default="")
    submitted: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True
    )
    correction_due: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Attachment(Screening, ExchangeRecord, Base):
    checksum_sha256: Mapped[str | None] = mapped_column(String(64), index=True)
    __tablename__ = "submission_documents"
    __table_args__ = (
        CheckConstraint("decision in ('PENDING','ACCEPTED','REPLACEMENT_REQUIRED')"),
        CheckConstraint(
            "security in ('SAFE','REVIEW','FAILED','SUSPICIOUS','CLEARED')"
        ),
        UniqueConstraint("submission_id", "slot", "version"),
        Index(
            "current_slot",
            "submission_id",
            "slot",
            unique=True,
            postgresql_where=text("current"),
        ),
    )
    submission_id: Mapped[int] = mapped_column(ForeignKey("submissions.id"), index=True)
    requirement: Mapped[int]
    slot: Mapped[int]
    version: Mapped[int]
    current: Mapped[bool] = mapped_column(default=True)
    locked: Mapped[bool] = mapped_column(default=False)
    filename: Mapped[str] = mapped_column(String(240))
    size: Mapped[int]
    storage_key: Mapped[str] = mapped_column(String(500), unique=True)
    scan: Mapped[dict] = mapped_column(JSONB)
    security: Mapped[str] = mapped_column(String(16), index=True)
    decision: Mapped[str] = mapped_column(String(24), default="PENDING")
    feedback: Mapped[str] = mapped_column(Text, default="")


class SubmissionEvent(ExchangeRecord, Base):
    __tablename__ = "submission_history"
    confirmed_type: Mapped[str | None] = mapped_column(String(32))
    submission_id: Mapped[int] = mapped_column(ForeignKey("submissions.id"), index=True)
    actor: Mapped[str] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32))
    feedback: Mapped[str] = mapped_column(Text)
    notes: Mapped[str] = mapped_column(Text)
    attachment_id: Mapped[int | None] = mapped_column(
        ForeignKey("submission_documents.id")
    )


class ExchangeMail(ExchangeRecord, Base):
    __tablename__ = "exchange_mail"
    notification_id: Mapped[UUID] = mapped_column(
        ForeignKey("notifications.id"), unique=True
    )
    attempts: Mapped[int] = mapped_column(default=0)
    sent: Mapped[bool] = mapped_column(default=False)

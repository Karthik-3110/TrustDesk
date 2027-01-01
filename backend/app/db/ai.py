"""Phase 4 derived data. The index row doubles as the durable job."""

from uuid import uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy import Column as C
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR

from app.db.base import Base


def ref(table, **kw):
    return C(ForeignKey(table + ".id", ondelete="CASCADE"), **kw)


class Record:
    id = C(Uuid, primary_key=True, default=uuid4, server_default=func.gen_random_uuid())
    created = C(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Knowledge(Record, Base):
    __tablename__ = "ai_indexes"
    document_id = ref("documents", unique=True)
    attachment_id = ref("submission_documents", unique=True)
    excluded = C(Boolean, server_default="false", nullable=False)
    cloud_version = ref("document_versions")
    status = C(String, server_default="QUEUED", nullable=False, index=True)
    attempts = C(Integer, server_default="0", nullable=False)
    lease = C(Uuid)
    due = C(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    indexed = C(DateTime(timezone=True))
    signature = C(String)
    error = C(String)
    pending_pages = C(JSONB(none_as_null=True))
    __table_args__ = (CheckConstraint("num_nonnulls(document_id,attachment_id)=1"),)


class Passage(Record, Base):
    __tablename__ = "ai_chunks"
    index_id = ref("ai_indexes", nullable=False)
    tenant_id = ref("tenants", nullable=False, index=True)
    owner = ref("users", nullable=False)
    document_id = ref("documents", index=True)
    version_id = ref("document_versions", index=True)
    application_id = ref("submissions", index=True)
    attachment_id = ref("submission_documents")
    position = C(Integer, nullable=False)
    page = C(Integer)
    heading = C(String)
    content = C(String, nullable=False)
    title = C(String, nullable=False)
    tokens = C(Integer, nullable=False)
    fingerprint = C(String, nullable=False)
    embedding = C(Vector(384), nullable=False)
    model = C(String, nullable=False)
    policy = C(String, nullable=False)
    updated = C(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    search = C(
        TSVECTOR,
        Computed("to_tsvector('english',title || ' ' || content)", persisted=True),
    )
    __table_args__ = (
        UniqueConstraint("index_id", "position"),
        Index("ai_search", search, postgresql_using="gin"),
        CheckConstraint(
            "(document_id IS NOT NULL AND version_id IS NOT NULL AND application_id IS NULL AND attachment_id IS NULL) OR (document_id IS NULL AND version_id IS NULL AND application_id IS NOT NULL AND attachment_id IS NOT NULL)"
        ),
    )


class Chat(Record, Base):
    __table_args__=(Index("ai_chat_history","tenant_id","user_id","scope","updated"),)
    __tablename__ = "ai_conversations"
    tenant_id = ref("tenants", nullable=False, index=True)
    user_id = ref("users", nullable=False, index=True)
    application_id = ref("submissions")
    scope = C(String, nullable=False)
    title = C(String, nullable=False, default="New conversation")
    updated = C(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class Turn(Record, Base):
    __tablename__ = "ai_messages"
    chat_id = ref("ai_conversations", nullable=False, index=True)
    question = C(String, nullable=False)
    answer = C(String, nullable=False)
    provider = C(String, nullable=False)
    sources = C(Integer, nullable=False)
    helpful = C(Boolean)
    record_context = C(JSONB(none_as_null=True))


class Citation(Record, Base):
    __tablename__ = "ai_citations"
    turn_id = ref("ai_messages", nullable=False)
    passage_id = ref("ai_chunks", nullable=False, index=True)
    number = C(Integer, nullable=False)
    __table_args__ = (UniqueConstraint("turn_id", "number"),)


class Decision(Record, Base):
    __tablename__ = "ai_decisions"
    intent = C(String, nullable=False)
    route = C(String, nullable=False)
    reason = C(String, nullable=False)
    latency = C(Float, nullable=False)
    details = C(JSONB, nullable=False)


class Usage(Record, Base):
    __tablename__ = "ai_usage"
    decision_id = ref("ai_decisions", nullable=False, index=True)
    provider = C(String, nullable=False)
    model = C(String, nullable=False)
    latency = C(Float, nullable=False)
    outcome = C(String, nullable=False)
    tokens = C(Integer)

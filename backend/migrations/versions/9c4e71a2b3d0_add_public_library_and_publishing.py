"""add_public_library_and_publishing

Revision ID: 9c4e71a2b3d0
Revises: 1852cc9f26c0
Create Date: 2026-12-26 17:15:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "9c4e71a2b3d0"
down_revision: Union[str, Sequence[str], None] = "1852cc9f26c0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Extend tenants (organizations) with public portal settings
    op.add_column(
        "tenants",
        sa.Column("public_discoverable", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )
    op.add_column(
        "tenants",
        sa.Column("allow_anonymous_reading", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )
    op.add_column("tenants", sa.Column("logo_url", sa.String(length=500), nullable=True))
    op.add_column("tenants", sa.Column("industry", sa.String(length=100), nullable=True))
    op.add_column("tenants", sa.Column("public_contact_email", sa.String(length=320), nullable=True))
    op.add_column(
        "tenants",
        sa.Column("public_contact_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )

    # 2. Create document_categories
    op.create_table(
        "document_categories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_default", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_by_user_id", sa.String(length=20), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "name", name="uq_document_category_tenant_name"),
    )
    op.create_index("ix_document_categories_tenant_id", "document_categories", ["tenant_id"])

    # 3. Extend documents with publication workflow columns
    op.drop_constraint("ck_document_scan_status", "documents", type_="check")
    op.create_check_constraint(
        "ck_document_scan_status",
        "documents",
        "scan_status IN ('pending', 'processing', 'safe', 'suspicious', 'requires_review', 'failed')",
    )

    op.add_column(
        "documents",
        sa.Column("publication_status", sa.String(length=30), server_default="draft", nullable=False),
    )
    op.add_column(
        "documents",
        sa.Column("visibility", sa.String(length=30), server_default="internal", nullable=False),
    )
    op.add_column(
        "documents",
        sa.Column("allow_public_download", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column("documents", sa.Column("public_title", sa.String(length=255), nullable=True))
    op.add_column("documents", sa.Column("public_description", sa.Text(), nullable=True))
    op.add_column("documents", sa.Column("category_id", sa.Uuid(), nullable=True))
    op.add_column(
        "documents",
        sa.Column("tags", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
    )
    op.add_column("documents", sa.Column("published_by_user_id", sa.String(length=20), nullable=True))
    op.add_column("documents", sa.Column("published_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("documents", sa.Column("unpublished_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("documents", sa.Column("current_version_id", sa.Uuid(), nullable=True))
    op.add_column("documents", sa.Column("storage_key", sa.String(length=500), nullable=True))
    op.add_column(
        "documents",
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_foreign_key(
        "fk_documents_category_id",
        "documents",
        "document_categories",
        ["category_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_documents_published_by_user_id",
        "documents",
        "users",
        ["published_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        "ck_document_publication_status",
        "documents",
        "publication_status IN ('draft', 'awaiting_publication', 'published', 'unpublished', 'internal')",
    )
    op.create_check_constraint(
        "ck_document_visibility",
        "documents",
        "visibility IN ('internal', 'public_authenticated', 'public_anonymous')",
    )

    # Existing SAFE documents move to awaiting_publication (NEVER auto-published!)
    op.execute(
        "UPDATE documents SET publication_status = 'awaiting_publication' "
        "WHERE scan_status = 'safe' AND publication_status = 'draft';"
    )

    # 4. Create document_versions
    op.create_table(
        "document_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.String(length=20), nullable=False),
        sa.Column("tenant_id", sa.String(length=20), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=150), nullable=True),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("checksum_sha256", sa.String(length=64), nullable=False),
        sa.Column("storage_key", sa.String(length=500), nullable=True),
        sa.Column("change_notes", sa.Text(), nullable=True),
        sa.Column("extraction_status", sa.String(length=30), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("chunk_count", sa.Integer(), nullable=False),
        sa.Column("scan_status", sa.String(length=30), nullable=False),
        sa.Column("risk_level", sa.String(length=20), nullable=False),
        sa.Column("safe_probability", sa.Float(), nullable=True),
        sa.Column("suspicious_probability", sa.Float(), nullable=True),
        sa.Column("model_version", sa.String(length=100), nullable=False),
        sa.Column("screening_summary", sa.Text(), nullable=False),
        sa.Column(
            "suspicious_chunks",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("uploaded_by_user_id", sa.String(length=20), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("approved_by_user_id", sa.String(length=20), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_current_published", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.CheckConstraint(
            "extraction_status IN ('completed', 'empty', 'failed', 'password_protected')",
            name="ck_doc_version_extraction_status",
        ),
        sa.CheckConstraint(
            "scan_status IN ('pending', 'processing', 'safe', 'suspicious', 'requires_review', 'failed')",
            name="ck_doc_version_scan_status",
        ),
        sa.CheckConstraint(
            "risk_level IN ('LOW', 'HIGH', 'REVIEW')",
            name="ck_doc_version_risk_level",
        ),
        sa.ForeignKeyConstraint(["approved_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["uploaded_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("document_id", "version_number", name="uq_document_version_number"),
    )
    op.create_index("ix_document_versions_document_id", "document_versions", ["document_id"])
    op.create_index("ix_document_versions_tenant_id", "document_versions", ["tenant_id"])

    # 5. Create document_chunks (strictly filtered for public search & AI Q&A)
    op.create_table(
        "document_chunks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.String(length=20), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.String(length=20), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["version_id"], ["document_versions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("version_id", "chunk_index", name="uq_document_chunk_version_index"),
    )
    op.create_index("ix_document_chunks_document_id", "document_chunks", ["document_id"])
    op.create_index("ix_document_chunks_version_id", "document_chunks", ["version_id"])
    op.create_index("ix_document_chunks_tenant_id", "document_chunks", ["tenant_id"])
    op.execute(
        "CREATE INDEX ix_document_chunks_fts ON document_chunks "
        "USING gin (to_tsvector('english', content));"
    )
    op.execute(
        "CREATE INDEX ix_documents_public_search ON documents "
        "(publication_status, visibility, scan_status);"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_documents_public_search;")
    op.execute("DROP INDEX IF EXISTS ix_document_chunks_fts;")
    op.drop_table("document_chunks")
    op.drop_table("document_versions")

    op.drop_constraint("ck_document_visibility", "documents", type_="check")
    op.drop_constraint("ck_document_publication_status", "documents", type_="check")
    op.drop_constraint("fk_documents_published_by_user_id", "documents", type_="foreignkey")
    op.drop_constraint("fk_documents_category_id", "documents", type_="foreignkey")

    for col in [
        "updated_at",
        "storage_key",
        "current_version_id",
        "unpublished_at",
        "published_at",
        "published_by_user_id",
        "tags",
        "category_id",
        "public_description",
        "public_title",
        "allow_public_download",
        "visibility",
        "publication_status",
    ]:
        op.drop_column("documents", col)

    op.drop_constraint("ck_document_scan_status", "documents", type_="check")
    op.create_check_constraint(
        "ck_document_scan_status",
        "documents",
        "scan_status IN ('safe', 'suspicious', 'requires_review', 'failed')",
    )

    op.drop_table("document_categories")

    for col in [
        "public_contact_enabled",
        "public_contact_email",
        "industry",
        "logo_url",
        "allow_anonymous_reading",
        "public_discoverable",
    ]:
        op.drop_column("tenants", col)

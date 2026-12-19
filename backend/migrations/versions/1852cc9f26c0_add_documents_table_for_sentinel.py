"""add_documents_table_for_sentinel

Revision ID: 1852cc9f26c0
Revises: 5f93c92d61c9
Create Date: 2026-12-19 17:08:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "1852cc9f26c0"
down_revision: Union[str, Sequence[str], None] = "5f93c92d61c9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create sequential document_id_seq and documents table for Sentinel screening."""
    op.execute(
        "CREATE SEQUENCE IF NOT EXISTS document_id_seq START WITH 1 INCREMENT BY 1;"
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION generate_document_id()
        RETURNS TEXT AS $$
        DECLARE
            seq_val BIGINT;
        BEGIN
            seq_val := nextval('document_id_seq');
            RETURN 'D' || LPAD(seq_val::text, GREATEST(3, LENGTH(seq_val::text)), '0');
        END;
        $$ LANGUAGE plpgsql;
        """
    )

    op.create_table(
        "documents",
        sa.Column(
            "id",
            sa.String(length=20),
            server_default=sa.text("generate_document_id()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(length=20), nullable=False),
        sa.Column("organization_id", sa.String(length=20), nullable=False),
        sa.Column("uploaded_by_user_id", sa.String(length=20), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=150), nullable=True),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("extraction_status", sa.String(length=30), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("chunk_count", sa.Integer(), nullable=False, server_default="0"),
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
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("scanned_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["uploaded_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.CheckConstraint(
            "extraction_status IN ('completed', 'empty', 'failed', 'password_protected')",
            name="ck_document_extraction_status",
        ),
        sa.CheckConstraint(
            "scan_status IN ('safe', 'suspicious', 'requires_review', 'failed')",
            name="ck_document_scan_status",
        ),
        sa.CheckConstraint(
            "risk_level IN ('LOW', 'HIGH', 'REVIEW')",
            name="ck_document_risk_level",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_documents_tenant_id", "documents", ["tenant_id"])


def downgrade() -> None:
    """Drop documents table and sequential document ID generator."""
    op.drop_index("ix_documents_tenant_id", table_name="documents")
    op.drop_table("documents")
    op.execute("DROP FUNCTION IF EXISTS generate_document_id();")
    op.execute("DROP SEQUENCE IF EXISTS document_id_seq;")

"""Separate origin, publication intent, retention and retry identity."""

import sqlalchemy as sa
from alembic import op

revision = "a1c8e54f7321"
down_revision = "9c4e71a2b3d0"


def upgrade():
    op.add_column(
        "documents", sa.Column("origin", sa.String(16), nullable=False, server_default="member")
    )
    op.add_column(
        "documents",
        sa.Column("intended_visibility", sa.String(16), nullable=False, server_default="internal"),
    )
    op.add_column(
        "documents", sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.add_column("documents", sa.Column("review_status", sa.String(16)))
    op.execute("UPDATE documents SET intended_visibility='public' WHERE publication_status='published'")
    op.create_check_constraint(
        "ck_external_private",
        "documents",
        "origin = 'member' OR (origin = 'external' AND intended_visibility = 'internal' AND visibility = 'internal' AND publication_status <> 'published')",
    )
    op.add_column("document_versions", sa.Column("request_id", sa.Uuid()))
    op.create_index(
        "uq_upload_request",
        "document_versions",
        ["tenant_id", "uploaded_by_user_id", "request_id"],
        unique=True,
    )
    op.create_index("ix_docs_workspace", "documents", ["tenant_id", "archived", "created_at"])
    op.create_index("ix_docs_submitter", "documents", ["uploaded_by_user_id", "origin"])
    op.create_index("ix_member_access", "memberships", ["user_id", "status"])
    op.create_index("ix_pending_email", "invitations", [sa.text("lower(invited_email)"), "status"])


def downgrade():
    # Losing origin on rollback could expose submissions to ordinary members.
    if op.get_bind().scalar(
        sa.text("SELECT EXISTS (SELECT 1 FROM documents WHERE origin='external' OR archived)")
    ):
        raise RuntimeError("Cannot remove privacy metadata while submissions or archived records exist.")
    for index in (
        "uq_upload_request",
        "ix_docs_workspace",
        "ix_docs_submitter",
        "ix_member_access",
        "ix_pending_email",
    ):
        op.drop_index(index)
    op.drop_column("document_versions", "request_id")
    op.drop_constraint("ck_external_private", "documents")
    for name in ("origin", "intended_visibility", "archived", "review_status"):
        op.drop_column("documents", name)

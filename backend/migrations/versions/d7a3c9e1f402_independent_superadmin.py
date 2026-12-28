"""Refactor platform_admins to independent singleton and add platform_admin_sessions.

Revision ID: d7a3c9e1f402
Revises: bac01588231a
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d7a3c9e1f402"
down_revision: Union[str, Sequence[str], None] = "bac01588231a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Replace legacy user-linked platform_admins mapping table with independent
    # singleton table. Users, organizations, memberships, and documents are untouched.
    op.drop_table("platform_admins")

    op.create_table(
        "platform_admins",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("id = 1", name="ck_platform_admin_singleton"),
    )

    op.create_table(
        "platform_admin_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("csrf_token", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "last_activity_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
    )
    op.create_index(
        "ix_platform_admin_sessions_token_hash",
        "platform_admin_sessions",
        ["token_hash"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_platform_admin_sessions_token_hash", table_name="platform_admin_sessions")
    op.drop_table("platform_admin_sessions")
    op.drop_table("platform_admins")

    op.create_table(
        "platform_admins",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.String(length=20),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            unique=True,
            nullable=False,
        ),
        sa.Column("role", sa.String(length=30), nullable=False, server_default="super_admin"),
        sa.Column(
            "granted_by_user_id",
            sa.String(length=20),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("role IN ('super_admin')", name="ck_platform_admin_role"),
    )

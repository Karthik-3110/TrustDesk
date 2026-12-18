"""add_tenant_description_and_member_role

Revision ID: 58b0648886ca
Revises: 534b37e016da
Create Date: 2026-12-18 21:41:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "58b0648886ca"
down_revision: Union[str, Sequence[str], None] = "534b37e016da"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add nullable description to tenants and allow 'member' in ck_membership_role."""
    op.add_column("tenants", sa.Column("description", sa.Text(), nullable=True))

    op.drop_constraint("ck_membership_role", "memberships", type_="check")
    op.create_check_constraint(
        "ck_membership_role",
        "memberships",
        "role IN ('owner', 'admin', 'reviewer', 'member')",
    )


def downgrade() -> None:
    """Remove description from tenants and restore ck_membership_role."""
    op.drop_constraint("ck_membership_role", "memberships", type_="check")
    op.create_check_constraint(
        "ck_membership_role",
        "memberships",
        "role IN ('owner', 'admin', 'reviewer')",
    )
    op.drop_column("tenants", "description")

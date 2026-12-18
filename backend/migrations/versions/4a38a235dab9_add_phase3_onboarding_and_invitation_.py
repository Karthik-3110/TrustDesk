"""add_phase3_onboarding_and_invitation_fields

Revision ID: 4a38a235dab9
Revises: 0efb495827bc
Create Date: 2026-12-18 22:07:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "4a38a235dab9"
down_revision: Union[str, Sequence[str], None] = "0efb495827bc"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add contact/description fields to organization_requests and allow 'member' invitations."""
    op.add_column(
        "organization_requests",
        sa.Column("description", sa.Text(), nullable=True),
    )
    op.add_column(
        "organization_requests",
        sa.Column("contact_person", sa.String(length=150), nullable=True),
    )
    op.add_column(
        "organization_requests",
        sa.Column("contact_email", sa.String(length=320), nullable=True),
    )
    op.add_column(
        "organization_requests",
        sa.Column("contact_number", sa.String(length=40), nullable=True),
    )

    op.drop_constraint("ck_invitation_role", "invitations", type_="check")
    op.create_check_constraint(
        "ck_invitation_role",
        "invitations",
        "role IN ('admin', 'reviewer', 'member')",
    )


def downgrade() -> None:
    """Revert Phase 3 additions."""
    op.drop_constraint("ck_invitation_role", "invitations", type_="check")
    op.create_check_constraint(
        "ck_invitation_role",
        "invitations",
        "role IN ('admin', 'reviewer')",
    )
    op.drop_column("organization_requests", "contact_number")
    op.drop_column("organization_requests", "contact_email")
    op.drop_column("organization_requests", "contact_person")
    op.drop_column("organization_requests", "description")

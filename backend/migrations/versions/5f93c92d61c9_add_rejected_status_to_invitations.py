"""add_rejected_status_to_invitations

Revision ID: 5f93c92d61c9
Revises: 4a38a235dab9
Create Date: 2026-12-19 11:12:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "5f93c92d61c9"
down_revision: Union[str, Sequence[str], None] = "4a38a235dab9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Allow 'rejected' status on invitations and add rejected_at timestamp."""
    op.add_column(
        "invitations",
        sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.drop_constraint("ck_invitation_status", "invitations", type_="check")
    op.create_check_constraint(
        "ck_invitation_status",
        "invitations",
        "status IN ('pending', 'accepted', 'rejected', 'expired', 'revoked')",
    )


def downgrade() -> None:
    """Revert rejected status and rejected_at column on invitations."""
    op.drop_constraint("ck_invitation_status", "invitations", type_="check")
    op.create_check_constraint(
        "ck_invitation_status",
        "invitations",
        "status IN ('pending', 'accepted', 'expired', 'revoked')",
    )
    op.drop_column("invitations", "rejected_at")

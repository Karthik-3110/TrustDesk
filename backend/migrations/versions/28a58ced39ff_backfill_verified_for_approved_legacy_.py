"""backfill_verified_for_approved_legacy_orgs

Revision ID: 28a58ced39ff
Revises: f120260001ab
Create Date: 2026-12-28 23:53:30.229308

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '28a58ced39ff'
down_revision: Union[str, Sequence[str], None] = 'f120260001ab'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    Safely carry forward prior Superadmin approvals for legacy active
    organizations that have an approved organization_requests record.
    Does not touch visibility flags, pending/rejected applications, or
    organizations lacking approval history.
    """
    op.execute(
        sa.text(
            """
            UPDATE tenants
            SET verification = 'verified'
            WHERE verification = 'legacy'
              AND status = 'active'
              AND EXISTS (
                  SELECT 1
                  FROM organization_requests r
                  WHERE r.approved_tenant_id = tenants.id
                    AND r.status = 'approved'
              )
            """
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE organization_requests
            SET checks = COALESCE(checks, '{}'::jsonb) || jsonb_build_object(
                'verification_method', 'SUPERADMIN_MANUAL',
                'verification_status', 'VERIFIED',
                'organization_status', 'ACTIVE',
                'backfilled_from_legacy_approval', true
            )
            WHERE status = 'approved'
              AND approved_tenant_id IS NOT NULL
              AND (checks IS NULL OR NOT (checks ? 'verification_method'))
            """
        )
    )


def downgrade() -> None:
    """Revert only records backfilled by this migration."""
    op.execute(
        sa.text(
            """
            UPDATE tenants
            SET verification = 'legacy'
            WHERE verification = 'verified'
              AND EXISTS (
                  SELECT 1
                  FROM organization_requests r
                  WHERE r.approved_tenant_id = tenants.id
                    AND r.status = 'approved'
                    AND COALESCE((r.checks->>'backfilled_from_legacy_approval')::boolean, false) = true
              )
            """
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE organization_requests
            SET checks = checks - 'verification_method' - 'verification_status' - 'organization_status' - 'backfilled_from_legacy_approval'
            WHERE COALESCE((checks->>'backfilled_from_legacy_approval')::boolean, false) = true
            """
        )
    )

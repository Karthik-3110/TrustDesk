"""Keep the requirement view of finalized submissions when advisory types change."""

from alembic import op
from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import JSONB

revision = "c8142fddd971"
down_revision = "b743d17a62ff"


def upgrade():
    op.add_column("submissions", Column("requirement_snapshot", JSONB))


def downgrade():
    op.drop_column("submissions", "requirement_snapshot")

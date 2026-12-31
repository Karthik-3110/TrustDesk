"""Pass screened extraction to the durable worker without repeating OCR."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "ab0400000002"
down_revision = "ab0400000001"


def upgrade():
    op.add_column("ai_indexes", sa.Column("pending_pages", JSONB()))


def downgrade():
    op.drop_column("ai_indexes", "pending_pages")

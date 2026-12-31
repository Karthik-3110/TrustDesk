"""Keep database source references with each conversation turn."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "ab0400000003"
down_revision = "ab0400000002"

def upgrade():
    op.add_column("ai_messages", sa.Column("record_context", JSONB(), nullable=True))

def downgrade():
    op.drop_column("ai_messages", "record_context")

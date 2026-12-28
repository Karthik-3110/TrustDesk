"""Enable the extension provided by the existing pgvector image."""
from alembic import op

revision = "b081d620ff24"
down_revision = "a1c8e54f7321"


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")


def downgrade():
    # The extension may predate TrustDesk or be shared with other schemas.
    pass

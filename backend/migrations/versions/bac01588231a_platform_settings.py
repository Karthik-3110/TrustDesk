"""Allow administrators to pause new workspace applications."""

import sqlalchemy as sa
from alembic import op

revision = "bac01588231a"
down_revision = "b081d620ff24"


def upgrade():
    op.create_table(
        "platform_settings",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("accept_requests", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.execute("INSERT INTO platform_settings (id) VALUES (1)")


def downgrade():
    op.drop_table("platform_settings")

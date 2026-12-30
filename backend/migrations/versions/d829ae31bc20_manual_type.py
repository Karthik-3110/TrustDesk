"""Keep reviewer type confirmations separate from classifier results."""

import sqlalchemy as sa
from alembic import op

revision = "d829ae31bc20"
down_revision = "c8142fddd971"


def upgrade():
    op.add_column(
        "submission_history", sa.Column("confirmed_type", sa.String(32), nullable=True)
    )


def downgrade():
    op.drop_column("submission_history", "confirmed_type")

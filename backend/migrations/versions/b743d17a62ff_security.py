"""Per-version Sentinel reports. Null means the new checks have never run."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "b743d17a62ff"
down_revision = "70b39fc41eef"
tables = ("document_versions", "submission_documents", "trust_evidence")
fields = dict(
    security_decision=sa.String(40),
    processing_status=sa.String(24),
    classification_status=sa.String(24),
    screened_at=sa.DateTime(timezone=True),
)


def upgrade():
    for table in tables:
        op.add_column(table, sa.Column("security_report", JSONB))
        if table != "document_versions":
            op.add_column(table, sa.Column("checksum_sha256", sa.String(64)))
        for name, kind in fields.items():
            op.add_column(table, sa.Column(name, kind))
        for name in [*fields, "checksum_sha256"]:
            op.create_index(f"ix_{table}_{name}", table, [name])


def downgrade():
    for table in tables:
        op.drop_index(f"ix_{table}_checksum_sha256", table_name=table)
        for name in [*fields, "security_report"]:
            op.drop_column(table, name)
        if table != "document_versions":
            op.drop_column(table, "checksum_sha256")

"""Archive retired scanner output without granting any new access."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "e417bd38a621"
down_revision = "d829ae31bc20"


def archive(old, at):
    report = {
        k: v
        for k, v in old.items()
        if k not in ("privacy", "privacy_confirmed", "history")
    }
    snapshot = {k: v for k, v in old.items() if k != "history"}
    if at:
        snapshot["screened_at"] = at.isoformat()
    report["history"] = [*old.get("history", []), snapshot]
    for key in ("warnings", "blocking_reasons"):
        report[key] = [x for x in old.get(key, []) if x != "PRIVACY_REVIEW"]
    # No release based on historic metadata. A separate offline job verifies
    # the original bytes and recreates missing search chunks before release.
    if old.get("final_decision") == "PRIVACY_REVIEW" and not report["blocking_reasons"]:
        report.update(
            final_decision="PROCESSING_PENDING",
            processing_status="PENDING",
            security_status="REVIEW",
            blocking_reasons=["PROCESSING_PENDING"],
            publication_eligible=False,
            submission_eligible=False,
            action="Rescan this version to complete screening.",
            needs_policy_rescan=True,
        )
    elif old.get("action", "").startswith("Privacy screening incomplete"):
        report.update(action="Retry security screening.", needs_policy_rescan=True)
    return report


def upgrade():
    conn = op.get_bind()
    for name in ("document_versions", "submission_documents", "trust_evidence"):
        table = sa.table(
            name,
            sa.column("id"),
            sa.column("screened_at"),
            sa.column("security_report", JSONB),
            sa.column("security_decision"),
            sa.column("processing_status"),
        )
        c = table.c
        rows = conn.execute(
            sa.select(c.id, c.screened_at, c.security_report)
            .where(
                c.security_report.has_key("privacy")
                | (c.security_decision == "PRIVACY_REVIEW")
            )
            .with_for_update()
        )
        for row in rows:
            if not row.security_report:
                continue
            report = archive(row.security_report, row.screened_at)
            changes = {"security_report": report}
            if report.get("needs_policy_rescan"):
                changes.update(
                    security_decision=report["final_decision"],
                    processing_status=report["processing_status"],
                )
            conn.execute(table.update().where(c.id == row.id).values(**changes))


def downgrade():
    # Old reports remain in history. Replaying them would overwrite later decisions.
    pass

"""Keep release policy independent of model probabilities."""

from datetime import UTC, datetime

from app.services.sentinel_service import REVIEW, VERSION

POLICY = "3.3"
ACTIONS = {
    "REJECT_UPLOAD": "Replace this file with a valid, unlocked document.",
    "QUARANTINE": "Malware detected. This file is quarantined. Upload a different file.",
    "PROCESSING_PENDING": "Security checks are temporarily unavailable. Retry verification.",
    "SCAN_FAILED": "Retry the scan or replace this file with a readable document.",
    "RESTRICTED_SECURITY_REVIEW": "Sentinel restricted possible prompt injection. A different document is required.",
    "MANUAL_SECURITY_REVIEW": REVIEW,
    "BUSINESS_REVIEW": "Check the requested type. Replace or continue for manual review.",
    "CLASSIFICATION_REVIEW": "Unable to identify the type confidently. Continue for manual review.",
    "DUPLICATE_WARNING": "Check that the repeated file is intentional.",
    "ELIGIBLE": "Security checks passed.",
}


def decide(report):
    av = report["malware"]["status"]
    match = report["classification"]["match_status"]
    sentinel = report["sentinel"]["scan_status"]
    public = report["purpose"] == "public"
    blocks = []
    warnings = []
    if report["validation"] == "INVALID":
        blocks.append("REJECT_UPLOAD")
    elif av == "INFECTED":
        blocks.append("QUARANTINE")
    elif av != "CLEAN":
        blocks.append(
            "PROCESSING_PENDING"
            if av in ("PENDING", "UNAVAILABLE", "SCANNING", "PROCESSING")
            else "SCAN_FAILED"
        )
    elif (
        report["validation"] != "VALID"
        or report["extraction"] != "completed"
        or sentinel not in ("safe", "suspicious", "requires_review")
    ):
        blocks.append("SCAN_FAILED")
    if sentinel == "suspicious":
        blocks.append("RESTRICTED_SECURITY_REVIEW")
    elif sentinel == "requires_review" and report.get("review") != "clear":
        blocks.append(
            "RESTRICTED_SECURITY_REVIEW"
            if report.get("review") == "block"
            else "MANUAL_SECURITY_REVIEW"
        )
    if match == "MISMATCH":
        warnings.append("BUSINESS_REVIEW")
    elif report["classification"].get("expected_type") and match in (
        "UNCERTAIN",
        "UNAVAILABLE",
    ):
        warnings.append("CLASSIFICATION_REVIEW")
    if report["duplicate"] not in ("NONE", "NOT_RUN"):
        warnings.append("DUPLICATE_WARNING")
    final = next(iter(blocks or warnings), "ELIGIBLE")
    state = {
        "PROCESSING_PENDING": "PENDING",
        "SCAN_FAILED": "FAILED",
        "QUARANTINE": "QUARANTINED",
        "REJECT_UPLOAD": "REJECTED",
    }.get(final, "COMPLETE")
    security = "REVIEW" if blocks else "SAFE"
    if final in ("QUARANTINE", "REJECT_UPLOAD", "RESTRICTED_SECURITY_REVIEW"):
        security = "BLOCKED"
    if report.get("policy_version", POLICY) not in ("3.2", POLICY):
        security = "BLOCKED" if blocks else "CLEARED"
    if av in ("SCANNING", "PROCESSING") and final == "PROCESSING_PENDING":
        security = "PROCESSING"
    report.update(
        policy_version=report.get("policy_version", POLICY),
        processing_status=state,
        security_status=security,
        final_decision=final,
        blocking_reasons=blocks,
        warnings=warnings,
        action=ACTIONS[final],
        publication_eligible=not blocks and public,
        submission_eligible=not blocks and report["purpose"] == "external",
    )
    if final == "PROCESSING_PENDING":
        report["action"] = "Screening in progress." if security == "PROCESSING" else ACTIONS[final]
    if final == "SCAN_FAILED":
        report["action"] = report.get("error") or (
            "Text extraction incomplete. Upload a clearer image or PDF."
            if report["extraction"] != "completed" and av == "CLEAN"
            else ACTIONS[final]
        )
    if final == "SCAN_FAILED" and av != "CLEAN":
        report["action"] = "Malware scanning failed. Retry verification."
    elif (
        final == "SCAN_FAILED"
        and report["extraction"] == "completed"
        and not report.get("error")
        and sentinel == "failed"
    ):
        report["action"] = "Prompt injection screening failed. Retry verification."
    if final == "REJECT_UPLOAD":
        report["action"] = report.get("error", report["action"])
    return report


def for_publication(report):
    """Re-evaluate an internal version in its new public context."""
    if (
        not report
        or report.get("policy_version") not in ("3.2", POLICY)
        or report.get("sentinel", {}).get("model_version") != VERSION
    ):
        return False
    return decide({**report, "purpose": "public"})["publication_eligible"]


def persist(row, report):
    previous = row.security_report
    if previous:
        snapshot = {k: v for k, v in previous.items() if k != "history"}
        if row.screened_at:
            snapshot["screened_at"] = row.screened_at.isoformat()
        report["history"] = [*previous.get("history", []), snapshot]
    row.security_report = decide(report)
    row.security_decision = report["final_decision"]
    row.processing_status = report["processing_status"]
    row.classification_status = report["classification"]["match_status"]
    row.screened_at = datetime.now(UTC)
    row.checksum_sha256 = report["sha256"]


def applicant_view(report):
    if not report:
        return None
    c = report["classification"]
    return {
        **{
            k: c.get(k)
            for k in (
                "expected_type",
                "predicted_type",
                "confidence",
                "match_status",
                "ml_predicted_type",
                "ml_confidence",
                "top_predictions",
                "prediction_margin",
                "diagnostics",
                "after_approval",
                "evidence_groups",
                "decision_source",
                "structural_evidence",
                "section_names",
                "evidence_strength",
                "final_detected_type",
                "policy_version",
            )
        },
        "quality": report.get("extraction_quality"),
        "ocr": report.get("ocr"),
        "action": ACTIONS["MANUAL_SECURITY_REVIEW"]
        if report["final_decision"] == "MANUAL_SECURITY_REVIEW"
        else report["action"]
        if report["duplicate"] != "ORGANIZATION"
        or report["final_decision"] != "DUPLICATE_WARNING"
        else ACTIONS["ELIGIBLE"],
        "duplicate": report["duplicate"]
        if report["duplicate"] in ("UNCHANGED", "APPLICATION")
        else None,
    }


def report_view(report, access, *, history=False):
    """Chunk scores are restricted to the tenant security team."""
    from app.core.tenant import PERMISSIONS

    if not report:
        return None
    # Legacy snapshots retain retired fields at rest only.
    view = {k: v for k, v in report.items() if k not in ("history", "privacy", "privacy_confirmed")}
    for key in ("warnings", "blocking_reasons"):
        view[key] = [reason for reason in report.get(key, []) if reason in ACTIONS]
    if report.get("final_decision") not in ACTIONS or "privacy" in report.get("action", "").lower():
        view.update(final_decision="REVIEW", action="Historical review decision.")
    if "submissions.security" not in PERMISSIONS[access.membership.role]:
        view["sentinel"] = {
            k: v for k, v in report["sentinel"].items() if k != "chunks"
        }
    if history:
        view["history"] = [
            report_view(item, access) for item in report.get("history", [])
        ]
    return view

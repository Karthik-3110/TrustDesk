"""Keep release policy independent of model probabilities."""

from datetime import UTC, datetime

POLICY = "3.1"
ACTIONS = {
    "REJECT_UPLOAD": "Replace this file with a valid, unlocked document.",
    "QUARANTINE": "Malware detected. This file is quarantined. Upload a different file.",
    "PROCESSING_PENDING": "Security checks are temporarily unavailable. Retry verification.",
    "SCAN_FAILED": "Retry the scan or replace this file with a readable document.",
    "RESTRICTED_SECURITY_REVIEW": "Sentinel restricted possible prompt injection. A different document is required.",
    "MANUAL_SECURITY_REVIEW": "Sentinel flagged possible prompt injection for manual security review. Wait for authorized clearance or replace this file.",
    "BUSINESS_REVIEW": "Check the requested type. Replace or continue for manual review.",
    "CLASSIFICATION_REVIEW": "Unable to identify the type confidently. Continue for manual review.",
    "PRIVACY_REVIEW": "Review personal information before publishing.",
    "DUPLICATE_WARNING": "Check that the repeated file is intentional.",
    "ELIGIBLE": "Security checks passed.",
}


def decide(report):
    av = report["malware"]["status"]
    privacy = report["privacy"]["status"]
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
            if av in ("PENDING", "UNAVAILABLE", "SCANNING")
            else "SCAN_FAILED"
        )
    elif (
        report["validation"] != "VALID"
        or report["extraction"] != "completed"
        or sentinel not in ("safe", "suspicious", "requires_review")
        or privacy not in ("CLEAR", "REVIEW", "SENSITIVE")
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
    if privacy in ("SENSITIVE", "REVIEW") and not report.get("privacy_confirmed"):
        (blocks if public else warnings).append("PRIVACY_REVIEW")
    if report["duplicate"] != "NONE":
        warnings.append("DUPLICATE_WARNING")
    final = next(
        iter(blocks or [x for x in warnings if x != "PRIVACY_REVIEW"]), "ELIGIBLE"
    )
    state = {
        "PROCESSING_PENDING": "PENDING",
        "SCAN_FAILED": "FAILED",
        "QUARANTINE": "QUARANTINED",
        "REJECT_UPLOAD": "REJECTED",
    }.get(final, "COMPLETE")
    report.update(
        policy_version=POLICY,
        processing_status=state,
        security_status="BLOCKED" if blocks else "CLEARED",
        final_decision=final,
        blocking_reasons=blocks,
        warnings=warnings,
        action=ACTIONS[final],
        publication_eligible=not blocks and public,
        submission_eligible=not blocks and report["purpose"] == "external",
    )
    if public and privacy == "SENSITIVE":
        report["action"] = (
            "Remove financial or government identifiers and upload a redacted copy."
            if final == "PRIVACY_REVIEW"
            else report["action"]
        )
    if final == "PROCESSING_PENDING":
        report["action"] = "Malware scanning pending. Retry verification."
    if final == "SCAN_FAILED":
        report["action"] = report.get("error") or (
            "Text extraction incomplete. Upload a clearer image or PDF."
            if report["extraction"] != "completed" and av == "CLEAN"
            else "Privacy screening incomplete. Retry verification."
            if av == "CLEAN" and privacy == "UNAVAILABLE"
            else ACTIONS[final]
        )
    if final == "SCAN_FAILED" and av != "CLEAN":
        report["action"] = "Malware scanning failed. Retry verification."
    elif (
        final == "SCAN_FAILED"
        and report["extraction"] == "completed"
        and sentinel == "failed"
    ):
        report["action"] = "Prompt injection screening failed. Retry verification."
    if final == "REJECT_UPLOAD":
        report["action"] = report.get("error", report["action"])
    return report


def for_publication(report):
    """Re-evaluate an internal version in its new public context."""
    if not report:
        return False
    return decide({**report, "purpose": "public"})["publication_eligible"]


def persist(row, report):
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

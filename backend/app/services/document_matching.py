"""Re-evaluate advisory types without changing scan, approval or version state."""

from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import update

from app.core.config import settings
from app.db.models import Attachment, AuditLog, Submission
from app.services.document_classifier import classifier, current, match
from app.services.document_evidence import suggestions
from app.services.extraction_service import extract_text_from_file
from app.services.risk_engine import decide
from app.services.screening_service import _extraction, _inference, _workers
from app.services.storage_service import compute_sha256, resolve_storage_path

FINAL = ("APPROVED", "REJECTED", "WITHDRAWN")


def resolve(requirements):
    for req in requirements:
        if not req.get("expected_type"):
            options = suggestions(req["name"])
            if len(options) == 1:
                req.update(expected_type=options[0], suggested_type=True)
    return requirements


def eligible(file):
    report = file.security_report or {}
    return (
        file.current
        and file.security in ("SAFE", "CLEARED")
        and report.get("security_status") in ("SAFE", "CLEARED")
        and report.get("malware", {}).get("status") == "CLEAN"
        and report.get("extraction") == "completed"
        and report.get("validation") == "VALID"
    )


def replace_result(file, result):
    old = file.security_report
    if old["classification"] == result:
        return
    # Retain historical probabilities and policy decisions privately without copying document text.
    entry = {
        "at": datetime.now(UTC).isoformat(),
        "classification": old["classification"],
        "decision": old["final_decision"],
    }
    file.scan = {
        **file.scan,
        "classification_history": [*file.scan.get("classification_history", []), entry],
    }
    report = decide({**old, "classification": result})
    if (
        report["security_status"] != old["security_status"]
        or report["submission_eligible"] != old["submission_eligible"]
    ):
        raise HTTPException(409, "Security checks need to be refreshed first.")
    file.security_report = report
    file.classification_status = result["match_status"]
    file.security_decision = report["final_decision"]


def correct(db, request, index, expected, actor=None):
    # Caller locks the request first. Only advisory metadata is editable after publication.
    requirements = request.spec["requirements"]
    old = requirements[index].get("expected_type")
    if old == expected:
        return
    db.execute(
        update(Submission)
        .where(
            Submission.request_id == request.id,
            Submission.status.in_(FINAL),
            Submission.requirement_snapshot.is_(None),
        )
        .values(requirement_snapshot=requirements, updated=Submission.updated)
    )
    updated = list(requirements)
    updated[index] = {
        **updated[index],
        "expected_type": expected,
        "suggested_type": False,
    }
    request.spec = {**request.spec, "requirements": updated}
    active = (
        db.query(Attachment)
        .join(Submission)
        .filter(
            Submission.request_id == request.id,
            Submission.status.notin_(FINAL),
            Attachment.requirement == index,
            Attachment.current,
        )
        .with_for_update()
    )
    for file in active:
        if eligible(file):
            result = file.security_report["classification"]
            if current(result):
                replace_result(file, match(result, expected))
            else:
                # Do not promote legacy predictions using an obsolete confidence rule.
                replace_result(
                    file,
                    {
                        **result,
                        "expected_type": expected,
                        "decision_source": "REFRESH_REQUIRED",
                        "final_detected_type": None,
                        "match_status": "NOT_APPLICABLE"
                        if expected == "ANY_TYPE"
                        else "UNCERTAIN",
                    },
                )
    db.add(
        AuditLog(
            tenant_id=request.tenant_id,
            actor_user_id=actor,
            action="exchange.type_corrected"
            if actor
            else "exchange.legacy_type_backfill",
            entity_type="document_request",
            entity_id=f"R{request.id:03d}",
            details={
                "requirement": index,
                "previous": old,
                "expected_type": expected,
                "source": "owner" if actor else "maintenance",
            },
        )
    )
    db.flush()


def recompute(db, file, expected):
    # No full extracted text is stored for private submissions. Modern results can be rematched directly.
    result = file.security_report["classification"]
    if current(result):
        return match(result, expected)
    path = resolve_storage_path(file.storage_key)
    digest = file.checksum_sha256
    db.rollback()
    if (
        not path
        or not digest
        or path.stat().st_size > settings.max_upload_bytes
        or compute_sha256(path.read_bytes()) != digest
    ):
        raise HTTPException(409, "File integrity could not be verified.")
    with _workers:
        with _extraction:
            extracted = extract_text_from_file(path)
        if (
            extracted.extraction_status != "completed"
            or len(extracted.pages) != extracted.page_count
        ):
            raise HTTPException(409, "Unable to read this document.")
        text = extracted.classification_text()
        if len(text) > 1_000_000:
            raise HTTPException(409, "Document exceeds the analysis limit.")
        with _inference:
            result = classifier.classify(
                text,
                expected,
                pages=extracted.page_count,
                quality=extracted.classification_quality(),
                ocr=extracted.ocr or path.suffix.lower() not in (".pdf", ".docx"),
            )
        if result["decision_source"] == "UNAVAILABLE":
            raise HTTPException(
                503, "Document identification is unavailable. Retry later."
            )
        return result

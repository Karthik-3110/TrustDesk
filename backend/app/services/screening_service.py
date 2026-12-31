"""A bounded synchronous worker. Every version runs the mandatory checks."""

import logging
import threading
import time
from datetime import UTC, datetime

from fastapi import HTTPException

from app.core.config import settings
from app.services import malware
from app.services.document_classifier import classifier
from app.services.extraction_service import (
    chunk_extracted_pages,
    extract_text,
)
from app.services.file_validation import (
    MIME,
    detect,
    structure,
    validate_upload,
)
from app.services.risk_engine import decide
from app.services.sentinel_service import VERSION as SENTINEL_VERSION
from app.services.sentinel_service import sentinel_service
from app.services.storage_service import compute_sha256, read_original

__all__ = ["MIME", "rescreen", "screen", "stage_for", "validate_upload"]

logger = logging.getLogger(__name__)
# PyMuPDF and the shared OCR runtime must not be called concurrently.
_extraction = threading.Lock()
_inference = threading.Lock()
_stages = {}

_workers = threading.BoundedSemaphore(settings.upload_concurrency)


def stage_for(user_id, request_id):
    return _stages.get((user_id, request_id))


def screen(
    data,
    ext,
    key,
    report,
    *,
    existing=False,
    checksum: str | None = None,
    detected_mime: str | None = None,
    extracted_pages=None,
):
    start = time.monotonic()
    diagnostics = {}
    result = {
        "extraction_status": "failed",
        "page_count": 0,
        "chunk_count": 0,
        "scan_status": "failed",
        "risk_level": "REVIEW",
        "safe_probability": None,
        "suspicious_probability": None,
        "suspicious_chunks": [],
        "model_version": SENTINEL_VERSION,
        "screening_summary": "Unable to finish screening.",
    }
    expected = report.get("expected_type")
    report.update(
        validation="PENDING",
        malware={"status": "PENDING"},
        classification={"expected_type": expected, "match_status": "UNAVAILABLE"},
        ocr="NOT_RUN",
        extraction="NOT_RUN",
        duplicate="NONE",
        sha256=checksum or compute_sha256(data),
        started=datetime.now(UTC).isoformat(),
        extraction_version="extract-3",
    )
    chunks = []
    try:
        with _workers:
            _stages[key] = "Validating file"
            report["mime"] = detected_mime or detect(data, ext)
            _stages[key] = "Scanning for malware"
            report["malware"] = malware.scan(data)
            if report["malware"]["status"] == "CLEAN":
                with _extraction:
                    _stages[key] = "Validating structure"
                    structure(data, ext)
                    report["validation"] = "VALID"
                    _stages[key] = "Extracting text"
                    extraction = extract_text(data, ext)
                report.update(
                    extraction=extraction.extraction_status,
                    **extraction.metadata(),
                )
                if extraction.error_detail:
                    report["error"] = extraction.error_detail
                result.update(
                    extraction_status=extraction.extraction_status,
                    page_count=extraction.page_count,
                )
                if (
                    extraction.extraction_status == "completed"
                    and extraction.page_count
                    == len(extraction.pages)
                    == report["pages_processed"]
                    and sum(len(p["text"]) for p in extraction.pages) <= 1000000
                ):
                    text = extraction.classification_text()
                    cfg = sentinel_service.candidate
                    if not cfg:
                        raise RuntimeError("Sentinel unavailable")
                    chunks = chunk_extracted_pages(
                        extraction.pages,
                        chunk_size=cfg.chunk_chars,
                        overlap=cfg.overlap,
                    )
                    if chunks:
                        with _inference:
                            _stages[key] = "Screening document"
                            prediction = sentinel_service.scan_chunks(chunks)
                            diagnostics = prediction.pop("diagnostics")
                            result.update(prediction)
                            result["chunk_count"] = len(chunks)
                            report["sentinel"] = result
                            _stages[key] = "Identifying document type"
                            report["classification"] = classifier.classify(
                                text,
                                expected,
                                pages=extraction.page_count,
                                ocr=extraction.ocr,
                                quality=extraction.classification_quality(),
                            )
                else:
                    if extraction.extraction_status == "completed":
                        report["extraction"] = result["extraction_status"] = "failed"
    except HTTPException as exc:
        report.update(
            validation="INVALID" if exc.status_code < 500 else "UNAVAILABLE",
            error=exc.detail,
        )
        if "password" in str(exc.detail):
            result["extraction_status"] = "password_protected"
    except Exception as exc:  # noqa: BLE001 - fail closed on native runtime errors
        logger.error("Screening failed (%s)", type(exc).__name__)
        result["scan_status"] = "failed"
    finally:
        _stages.pop(key, None)
    # Never release a late result after the screening budget has expired.
    if (
        time.monotonic() - start >= 240
        and report["malware"]["status"] == "CLEAN"
        and report["validation"] == "VALID"
    ):
        report["error"] = "Screening timed out. Retry verification."
        result.update(scan_status="failed", screening_summary=report["error"])
        diagnostics.pop("result", None)
    report.update(
        duration_ms=round((time.monotonic() - start) * 1000),
        sentinel={
            k: result[k]
            for k in (
                "scan_status",
                "model_version",
                "suspicious_probability",
                "risk_level",
                "screening_summary",
            )
        },
    )
    if not chunks and report["extraction"] != "completed":
        report["sentinel"].update(
            scan_status="NOT_RUN",
            risk_level=None,
            screening_summary="Requires readable, validated content.",
        )
    report["sentinel"].update(diagnostics)
    report["sentinel"].setdefault("chunks", [])
    decide(report)
    if report["final_decision"] == "REJECT_UPLOAD" and not existing:
        raise HTTPException(415, report["action"])
    if report["blocking_reasons"] and report["final_decision"] not in (
        "MANUAL_SECURITY_REVIEW",
        "RESTRICTED_SECURITY_REVIEW",
    ):
        result.update(
            scan_status="failed",
            screening_summary=report.get("error", report["action"]),
        )
    if extracted_pages is not None and result.get("scan_status") == "safe" and chunks:
        extracted_pages.extend({"page": p["page"], "text": p["text"].replace("\x00", " ")} for p in extraction.pages)
    return result, chunks


def rescreen(db, row, report, user):
    from app.services.storage_service import resolve_storage_path

    path = resolve_storage_path(row.storage_key)
    if (
        not path
        or not path.is_file()
        or path.stat().st_size > settings.max_upload_bytes
    ):
        raise HTTPException(409, "Original unavailable. Upload a replacement.")
    checksum = row.checksum_sha256
    db.rollback()
    data, actual = read_original(path)
    if checksum and checksum != actual:
        raise HTTPException(409, "File integrity check failed.")
    ext = path.suffix.lower()
    if not data or ext not in MIME:
        raise HTTPException(409, "Original unavailable. Upload a replacement.")
    return screen(data, ext, (user, None), report, existing=True, checksum=actual)

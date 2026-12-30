"""A bounded synchronous worker. Only context-independent NLP results are cached."""

import logging
import tempfile
import threading
import time
from collections import OrderedDict
from datetime import UTC, datetime
from pathlib import Path

from fastapi import HTTPException

from app.core.config import settings
from app.services import malware, privacy
from app.services.document_classifier import VERSION, classifier
from app.services.extraction_service import (
    chunk_extracted_pages,
    extract_text_from_file,
)
from app.services.file_validation import (
    MIME,
    detect,
    structure,
    validate_upload,
)
from app.services.risk_engine import POLICY, decide
from app.services.sentinel_service import sentinel_service
from app.services.sentinel_v2_service import sentinel_v2_service
from app.services.storage_service import compute_sha256

__all__ = ["MIME", "rescreen", "screen", "stage_for", "validate_upload"]

logger = logging.getLogger(__name__)
# PyMuPDF and the shared OCR runtime must not be called concurrently.
_extraction = threading.Lock()
_inference = threading.Lock()
_stages = {}

_workers = threading.BoundedSemaphore(settings.upload_concurrency)
_cache = OrderedDict()


def stage_for(user_id, request_id):
    return _stages.get((user_id, request_id))


def cache_key(scope, report):
    av = report["malware"]
    return (
        scope,
        report["sha256"],
        av["version"],
        av["signature"],
        "extract-2",
        report["sentinel"]["model_version"],
        VERSION,
        privacy.VERSION,
        POLICY,
    )


def privacy_findings(scope, report, text):
    """Called under the inference lock after a fresh antivirus and Sentinel check."""
    key = cache_key(scope, report)
    enabled = settings.document_scan_cache_enabled and privacy.engine is not None
    cached = _cache.get(key)
    if (
        enabled
        and cached
        and time.monotonic() - cached[0] < settings.document_scan_cache_ttl_hours * 3600
    ):
        return cached[1]
    findings = privacy.detect(text)
    if enabled and findings["status"] != "UNAVAILABLE":
        _cache[key] = (time.monotonic(), findings)
        if len(_cache) > 256:
            _cache.popitem(last=False)
    return findings


def screen(data, ext, key, report, scope, *, existing=False):
    start = time.monotonic()
    v2 = settings.sentinel_active_version == "v2"
    result = {
        "extraction_status": "failed",
        "page_count": 0,
        "chunk_count": 0,
        "scan_status": "failed",
        "risk_level": "REVIEW",
        "safe_probability": None,
        "suspicious_probability": None,
        "suspicious_chunks": [],
        "model_version": settings.sentinel_v2_model_version
        if v2
        else settings.sentinel_model_version,
        "screening_summary": "Unable to finish screening.",
    }
    expected = report.get("expected_type")
    report.update(
        validation="PENDING",
        malware={"status": "PENDING"},
        privacy={"status": "PENDING"},
        classification={"expected_type": expected, "match_status": "UNAVAILABLE"},
        ocr="NOT_RUN",
        extraction="NOT_RUN",
        duplicate="NONE",
        sha256=compute_sha256(data),
        started=datetime.now(UTC).isoformat(),
        extraction_version="extract-2",
    )
    chunks = []
    try:
        with _workers:
            _stages[key] = "Validating file"
            report["mime"] = detect(data, ext)
            _stages[key] = "Scanning for malware"
            report["malware"] = malware.scan(data)
            if report["malware"]["status"] == "CLEAN":
                with (
                    _extraction,
                    tempfile.TemporaryDirectory(prefix="trustdesk_scan_") as folder,
                ):
                    _stages[key] = "Validating structure"
                    structure(data, ext)
                    report["validation"] = "VALID"
                    path = Path(folder) / ("source" + ext)
                    path.write_bytes(data)
                    _stages[key] = "Extracting text"
                    extraction = extract_text_from_file(path)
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
                    and sum(len(p["text"]) for p in extraction.pages) <= 1000000
                ):
                    text = "\n".join(p["text"] for p in extraction.pages)
                    chunks = chunk_extracted_pages(extraction.pages)
                    if chunks:
                        with _inference:
                            _stages[key] = "Screening document"
                            result.update(
                                (
                                    sentinel_v2_service if v2 else sentinel_service
                                ).scan_chunks(chunks)
                            )
                            result["chunk_count"] = len(chunks)
                            report["sentinel"] = result
                            _stages[key] = "Identifying document type"
                            report["classification"] = classifier.classify(
                                text,
                                expected,
                                pages=extraction.page_count,
                                ocr=extraction.ocr,
                                quality=report["extraction_quality"],
                            )
                            _stages[key] = "Checking privacy"
                            report["privacy"] = privacy_findings(scope, report, text)
                else:
                    if extraction.extraction_status == "completed":
                        report["extraction"] = result["extraction_status"] = "failed"
    except HTTPException as exc:
        report.update(validation="INVALID", error=exc.detail)
        if "password" in str(exc.detail):
            result["extraction_status"] = "password_protected"
    except Exception as exc:  # noqa: BLE001 - fail closed on native runtime errors
        logger.error("Screening failed (%s)", type(exc).__name__)
        result["scan_status"] = "failed"
    finally:
        _stages.pop(key, None)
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
    if not chunks:
        report["sentinel"].update(
            scan_status="NOT_RUN",
            risk_level=None,
            screening_summary="Requires readable, validated content.",
        )
    report["sentinel"]["chunks"] = [
        {k: v for k, v in item.items() if k != "text_excerpt"}
        for item in result["suspicious_chunks"]
    ]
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
    return result, chunks


def rescreen(db, row, scope, report, user):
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
    data = path.read_bytes()
    if checksum and checksum != compute_sha256(data):
        raise HTTPException(409, "File integrity check failed.")
    return screen(data, path.suffix.lower(), (user, None), report, scope, existing=True)

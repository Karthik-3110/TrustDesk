"""A single bounded path for originals, submissions and replacement versions."""

import io
import logging
import tempfile
import threading
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from fastapi import HTTPException
from PIL import Image

from app.core.config import settings
from app.services.extraction_service import (
    chunk_extracted_pages,
    extract_text_from_file,
    is_supported_file,
    sanitize_filename,
)
from app.services.sentinel_service import sentinel_service
from app.services.sentinel_v2_service import sentinel_v2_service

logger = logging.getLogger(__name__)
# PyMuPDF and the shared OCR runtime must not be called concurrently.
_extraction = threading.Lock()
_inference = threading.Lock()
_stages = {}

MIME = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".png": "image/png",
    ".jpeg": "image/jpeg",
    ".jpg": "image/jpeg",
    ".bmp": "image/bmp",
    ".webp": "image/webp",
    ".tiff": "image/tiff",
}


def stage_for(user_id, request_id):
    return _stages.get((user_id, request_id))


def validate_upload(upload):
    name = sanitize_filename(upload.filename)
    ext = Path(name).suffix.lower()
    if len(name) > 240 or not is_supported_file(name, upload.content_type):
        raise HTTPException(
            415, "Use a PDF, DOCX, PNG, JPG, WEBP, BMP or TIFF file with a shorter name."
        )
    data = upload.file.read(settings.max_upload_bytes + 1)
    if not data:
        raise HTTPException(400, "The file is empty.")
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(413, "The file exceeds the upload limit.")
    try:
        if ext == ".pdf":
            if not data.startswith(b"%PDF-"):
                raise ValueError()
        elif ext == ".docx":
            with ZipFile(io.BytesIO(data)) as archive:
                items = archive.infolist()
                if (
                    "word/document.xml" not in archive.namelist()
                    or len(items) > 2000
                    or sum(i.file_size for i in items) > 64 * 1024 * 1024
                    or any(i.filename.lower().endswith("vbaproject.bin") for i in items)
                ):
                    raise ValueError()
        else:
            expected_format = "JPEG" if ext in (".jpg", ".jpeg") else ext[1:].upper()
            with Image.open(io.BytesIO(data), formats=[expected_format]) as image:
                if (
                    image.mode == "I"
                    or Image.MIME.get(image.format) != MIME[ext]
                    or image.width * image.height > 24_000_000
                    or getattr(image, "n_frames", 1) != 1
                ):
                    raise ValueError()
                image.verify()
    except (BadZipFile, ValueError, OSError, Image.DecompressionBombError, SyntaxError) as exc:
        raise HTTPException(
            415, "Check the file format and size. Use a single frame for images."
        ) from exc
    return name, ext, data


def screen(data, ext, key):
    try:
        with _extraction, tempfile.TemporaryDirectory(prefix="trustdesk_scan_") as folder:
            _stages[key] = "Extracting text"
            path = Path(folder) / ("source" + ext)
            path.write_bytes(data)
            extraction = extract_text_from_file(path)
        v2 = settings.sentinel_active_version == "v2"
        result = dict(
            extraction_status=extraction.extraction_status,
            page_count=extraction.page_count,
            chunk_count=0,
            scan_status="requires_review",
            risk_level="REVIEW",
            safe_probability=None,
            suspicious_probability=None,
            suspicious_chunks=[],
            model_version=settings.sentinel_v2_model_version if v2 else settings.sentinel_model_version,
            screening_summary=extraction.error_detail or "No readable text was found.",
        )
        if extraction.extraction_status != "completed":
            return result, []
        if sum(len(p["text"]) for p in extraction.pages) > 1_000_000:
            result.update(
                extraction_status="failed", screening_summary="Split this file into smaller documents."
            )
            return result, []
        chunks = chunk_extracted_pages(extraction.pages)
        if not chunks:
            result.update(extraction_status="empty")
            return result, []
        result["chunk_count"] = len(chunks)
        try:
            with _inference:
                _stages[key] = "Scanning"
                result.update((sentinel_v2_service if v2 else sentinel_service).scan_chunks(chunks))
        except Exception as exc:
            logger.error("Screening failed (%s)", type(exc).__name__)
            result.update(
                scan_status="failed",
                screening_summary="We couldn't complete the security scan. Please try again.",
            )
        return result, chunks
    finally:
        _stages.pop(key, None)

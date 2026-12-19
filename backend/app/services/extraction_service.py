import io
import logging
import threading
from dataclasses import dataclass
from pathlib import Path

import docx
import numpy as np
import pymupdf
from PIL import Image, UnidentifiedImageError
from rapidocr_onnxruntime import RapidOCR

from app.core.config import settings

logger = logging.getLogger("trustdesk.extraction")

ALLOWED_EXTENSIONS = {
    ".pdf",
    ".docx",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".bmp",
    ".tiff",
}

ALLOWED_MIME_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "image/png",
    "image/jpeg",
    "image/webp",
    "image/bmp",
    "image/tiff",
    "application/octet-stream",
}

_ocr_lock = threading.Lock()
_ocr_engine: RapidOCR | None = None


def _get_ocr_engine() -> RapidOCR:
    global _ocr_engine
    if _ocr_engine is None:
        with _ocr_lock:
            if _ocr_engine is None:
                _ocr_engine = RapidOCR()
    return _ocr_engine


def _run_ocr_on_image_bytes(image_bytes: bytes) -> str:
    with Image.open(io.BytesIO(image_bytes)) as img:
        rgb = img.convert("RGB")
        arr = np.array(rgb)
    engine = _get_ocr_engine()
    result, _ = engine(arr)
    if not result:
        return ""
    lines = [entry[1] for entry in result if len(entry) >= 2 and entry[1]]
    return "\n".join(lines).strip()


@dataclass
class ExtractionResult:
    extraction_status: str  # completed | empty | password_protected | failed
    page_count: int
    pages: list[dict]  # [{"page": int, "text": str}]
    error_detail: str | None = None


def sanitize_filename(filename: str | None) -> str:
    if not filename:
        return "document"
    cleaned = Path(filename).name.strip()
    return cleaned or "document"


def is_supported_file(filename: str, content_type: str | None) -> bool:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        return False
    if content_type:
        ct = content_type.split(";", 1)[0].strip().lower()
        if ct and ct not in ALLOWED_MIME_TYPES:
            return False
    return True


def extract_text_from_file(file_path: Path) -> ExtractionResult:
    """
    Extract text from PDF (native + scanned OCR), DOCX, or Image files.
    Never logs raw document text.
    """
    ext = file_path.suffix.lower()

    if ext == ".pdf":
        return _extract_pdf(file_path)
    if ext == ".docx":
        return _extract_docx(file_path)
    if ext in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"}:
        return _extract_image(file_path)

    return ExtractionResult(
        extraction_status="failed",
        page_count=0,
        pages=[],
        error_detail="Unsupported file format.",
    )


def _extract_pdf(file_path: Path) -> ExtractionResult:
    try:
        doc = pymupdf.open(str(file_path))
    except Exception as exc:
        logger.warning("Failed to open PDF file: %s", type(exc).__name__)
        return ExtractionResult(
            extraction_status="failed",
            page_count=0,
            pages=[],
            error_detail="Corrupted or unreadable PDF file.",
        )

    try:
        if doc.needs_pass:
            return ExtractionResult(
                extraction_status="password_protected",
                page_count=len(doc),
                pages=[],
                error_detail="PDF is password-protected and cannot be scanned automatically.",
            )

        total_pages = len(doc)
        if total_pages == 0:
            return ExtractionResult(
                extraction_status="empty",
                page_count=0,
                pages=[],
                error_detail="PDF contains no pages.",
            )

        if total_pages > settings.max_document_pages:
            return ExtractionResult(
                extraction_status="failed",
                page_count=total_pages,
                pages=[],
                error_detail=(
                    f"PDF exceeds maximum allowed page limit ({settings.max_document_pages} pages)."
                ),
            )

        pages: list[dict] = []
        for idx, page in enumerate(doc, start=1):
            text = (page.get_text("text") or "").strip()
            if len(text) < 25:
                try:
                    pix = page.get_pixmap(dpi=200)
                    ocr_text = _run_ocr_on_image_bytes(pix.tobytes("png"))
                    if ocr_text:
                        text = ocr_text
                except Exception as exc:
                    logger.warning(
                        "OCR fallback failed on PDF page %d: %s",
                        idx,
                        type(exc).__name__,
                    )
            if text:
                pages.append({"page": idx, "text": text})

        if not pages:
            return ExtractionResult(
                extraction_status="empty",
                page_count=total_pages,
                pages=[],
                error_detail="No readable text found in PDF.",
            )

        return ExtractionResult(
            extraction_status="completed",
            page_count=total_pages,
            pages=pages,
        )
    except Exception as exc:
        logger.warning("PDF extraction error: %s", type(exc).__name__)
        return ExtractionResult(
            extraction_status="failed",
            page_count=0,
            pages=[],
            error_detail="Corrupted or unreadable PDF content.",
        )
    finally:
        doc.close()


def _extract_docx(file_path: Path) -> ExtractionResult:
    try:
        document = docx.Document(str(file_path))
    except Exception as exc:
        logger.warning("Failed to open DOCX file: %s", type(exc).__name__)
        return ExtractionResult(
            extraction_status="failed",
            page_count=0,
            pages=[],
            error_detail="Corrupted or unreadable DOCX file.",
        )

    parts: list[str] = []
    for para in document.paragraphs:
        if para.text and para.text.strip():
            parts.append(para.text.strip())

    for table in document.tables:
        for row in table.rows:
            row_cells = [cell.text.strip() for cell in row.cells if cell.text and cell.text.strip()]
            if row_cells:
                parts.append(" | ".join(row_cells))

    combined = "\n".join(parts).strip()
    if not combined:
        return ExtractionResult(
            extraction_status="empty",
            page_count=1,
            pages=[],
            error_detail="DOCX document contains no readable text.",
        )

    return ExtractionResult(
        extraction_status="completed",
        page_count=1,
        pages=[{"page": 1, "text": combined}],
    )


def _extract_image(file_path: Path) -> ExtractionResult:
    try:
        raw_bytes = file_path.read_bytes()
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img.verify()
        text = _run_ocr_on_image_bytes(raw_bytes)
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        logger.warning("Image validation/OCR failed: %s", type(exc).__name__)
        return ExtractionResult(
            extraction_status="failed",
            page_count=0,
            pages=[],
            error_detail="Corrupted or unreadable image file.",
        )
    except Exception as exc:
        logger.warning("Unexpected OCR failure: %s", type(exc).__name__)
        return ExtractionResult(
            extraction_status="failed",
            page_count=0,
            pages=[],
            error_detail="Image OCR extraction failed.",
        )

    if not text:
        return ExtractionResult(
            extraction_status="empty",
            page_count=1,
            pages=[],
            error_detail="No readable text detected in image.",
        )

    return ExtractionResult(
        extraction_status="completed",
        page_count=1,
        pages=[{"page": 1, "text": text}],
    )


def chunk_extracted_pages(
    pages: list[dict],
    *,
    chunk_size: int = 800,
    overlap: int = 100,
) -> list[dict]:
    """Split extracted pages into manageable overlapping chunks for Sentinel."""
    chunks: list[dict] = []
    chunk_index = 0

    for page_item in pages:
        page_num = page_item["page"]
        text = page_item["text"].strip()
        if not text:
            continue

        if len(text) <= chunk_size:
            chunks.append(
                {
                    "chunk_index": chunk_index,
                    "page": page_num,
                    "text": text,
                }
            )
            chunk_index += 1
            continue

        start = 0
        step = max(1, chunk_size - overlap)
        while start < len(text):
            segment = text[start : start + chunk_size].strip()
            if segment:
                chunks.append(
                    {
                        "chunk_index": chunk_index,
                        "page": page_num,
                        "text": segment,
                    }
                )
                chunk_index += 1
            if start + chunk_size >= len(text):
                break
            start += step

    return chunks

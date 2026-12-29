import io
import re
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
                _ocr_engine = RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)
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
    ocr: bool = False


def sanitize_filename(filename: str | None) -> str:
    if not filename:
        return "document"
    cleaned = re.sub(r'[\x00-\x1f"<>:/\\|?*]', "_", Path(filename.replace("\\", "/")).name).strip(" .")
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
        used_ocr=False
        for idx, page in enumerate(doc, start=1):
            text = (page.get_text("text") or "").strip()
            if len(text) < 25 or text.count("\ufffd") > len(text)*0.05:
                try:
                    if page.rect.width * page.rect.height * (200 / 72) ** 2 > 24_000_000:
                        raise ValueError("Page exceeds OCR pixel budget")
                    used_ocr=True
                    pix = page.get_pixmap(dpi=200)
                    ocr_text = _run_ocr_on_image_bytes(pix.tobytes("png"))
                    if ocr_text and text.casefold() not in ocr_text.casefold():
                        text = (text+"\n"+ocr_text).strip()
                    elif ocr_text:
                        text = ocr_text
                except Exception as exc:
                    logger.warning(
                        "OCR fallback failed on PDF page %d: %s",
                        idx,
                        type(exc).__name__,
                    )
                    return ExtractionResult("failed", total_pages, [], "Could not read a scanned page.")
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
            pages=pages, ocr=used_ocr,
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
    for block in document.iter_inner_content():
        if isinstance(block, docx.text.paragraph.Paragraph):
            if block.text.strip():
                parts.append(block.text.strip())
        else:
            for row in block.rows:
                cells=[cell.text.strip() for cell in row.cells if cell.text.strip()]
                if cells:
                    parts.append(" | ".join(cells))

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
    """
    Split extracted pages into overlapping, sentence/word-aware chunks for Sentinel.
    Preserves page references, avoids splitting words mid-token, and skips empty chunks.
    """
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
        min_advance = max(1, chunk_size - overlap)
        text_len = len(text)

        while start < text_len:
            raw_end = min(start + chunk_size, text_len)
            end = raw_end

            # Prefer breaking cleanly at a sentence or word boundary when not at end of page.
            if raw_end < text_len:
                search_start = start + max(chunk_size // 2, min_advance // 2)
                window = text[search_start:raw_end]
                best_split = -1
                for marker in (". ", "! ", "? ", "\n", " "):
                    pos = window.rfind(marker)
                    if pos != -1:
                        best_split = search_start + pos + (1 if marker != " " else 0)
                        break
                if best_split > start:
                    end = best_split

            segment = text[start:end].strip()
            if segment:
                chunks.append(
                    {
                        "chunk_index": chunk_index,
                        "page": page_num,
                        "text": segment,
                    }
                )
                chunk_index += 1

            if end >= text_len:
                break

            next_start = max(start + 1, end - overlap)
            # Snap next_start forward to a word boundary to avoid starting mid-word.
            if next_start < text_len and not text[next_start].isspace():
                space_pos = text.find(" ", next_start, min(text_len, next_start + 40))
                if space_pos != -1 and space_pos < end:
                    next_start = space_pos + 1
            start = next_start

    return chunks

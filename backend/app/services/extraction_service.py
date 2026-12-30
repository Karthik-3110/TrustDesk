import io
import logging
import re
import threading
from dataclasses import dataclass
from pathlib import Path

import docx
import numpy as np
import pymupdf
from PIL import Image, ImageOps, UnidentifiedImageError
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


def _run_ocr_on_image_bytes(image_bytes, scores):
    with Image.open(io.BytesIO(image_bytes)) as img:
        if img.width * img.height > 24_000_000 or max(img.size) > 16000:
            raise ValueError("OCR pixel limit")
        image = ImageOps.exif_transpose(img)
        if "A" in image.getbands() or "transparency" in image.info:
            rgba = image.convert("RGBA")
            image = Image.new("RGB", rgba.size, "white")
            image.paste(rgba, mask=rgba.getchannel("A"))
        else:
            image = image.convert("RGB")
    scale = min(2, 2400 / max(image.size))
    if scale < 1 or max(image.size) < 1100:
        image = image.resize(
            tuple(max(1, round(x * scale)) for x in image.size),
            Image.Resampling.LANCZOS,
        )
    engine = _get_ocr_engine()

    def recognize(source):
        # RapidOCR expects BGR arrays and applies its line orientation classifier.
        result, _ = engine(np.asarray(source)[:, :, ::-1].copy())
        lines = [x for x in (result or []) if len(x) >= 2 and x[1]]
        return "\n".join(x[1] for x in lines).strip(), [
            float(x[2]) for x in lines if len(x) > 2
        ]

    text, confidence = recognize(image)
    if len(text.split()) < 6 or (confidence and min(confidence) < 0.65):
        extra, alternate = recognize(
            ImageOps.autocontrast(image.convert("L")).convert("RGB")
        )
        # Retain the original reading for mandatory screening.
        if extra and not text:
            text, confidence = extra, alternate
        elif extra and len(extra.split()) > len(text.split()):
            known = set(text.casefold().splitlines())
            text = "\n".join(
                [
                    text,
                    *(
                        line
                        for line in extra.splitlines()
                        if line.casefold() not in known
                    ),
                ]
            )
            confidence.extend(alternate)
    scores.extend(confidence)
    return text


@dataclass
class ExtractionResult:
    extraction_status: str  # completed | empty | password_protected | failed
    page_count: int
    pages: list[dict]  # [{"page": int, "text": str}]
    error_detail: str | None = None
    ocr: bool = False
    scores: list[float] | None = None
    processed: int | None = None

    def metadata(self):
        text = " ".join(p["text"] for p in self.pages)
        confidence = sum(self.scores) / len(self.scores) if self.scores else None
        failed = self.extraction_status == "failed"
        poor = (
            len(text) < 25
            or len(text.split()) < 4
            or (confidence is not None and confidence < 0.65)
        )
        quality = "FAILED" if failed else "LOW_QUALITY" if poor else "COMPLETED"
        return {
            "ocr": "OCR_" + quality if self.ocr else "OCR_NOT_REQUIRED",
            "ocr_performed": self.ocr,
            "ocr_confidence": confidence,
            "extraction_quality": quality,
            "characters": len(text),
            "words": len(text.split()),
            "pages_processed": self.processed
            if self.processed is not None
            else self.page_count,
        }


def sanitize_filename(filename: str | None) -> str:
    if not filename:
        return "document"
    cleaned = re.sub(
        r'[\x00-\x1f"<>:/\\|?*]', "_", Path(filename.replace("\\", "/")).name
    ).strip(" .")
    return cleaned or "document"


def canonical_mime(content_type):
    value = (content_type or "").split(";", 1)[0].strip().lower()
    return {
        "image/jpg": "image/jpeg",
        "image/pjpeg": "image/jpeg",
        "image/x-png": "image/png",
        "image/x-ms-bmp": "image/bmp",
        "application/x-pdf": "application/pdf",
        "image/x-tiff": "image/tiff",
    }.get(value, value)


def is_supported_file(filename: str, content_type: str | None) -> bool:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        return False
    if content_type:
        ct = canonical_mime(content_type)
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
    except Exception as exc:  # noqa: BLE001 - contain native parser and OCR errors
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
        used_ocr = False
        scores = []
        for idx, page in enumerate(doc, start=1):
            text = (page.get_text("text") or "").strip()
            if len(text) < 25 or text.count("\ufffd") > len(text) * 0.05:
                try:
                    longest = max(page.rect.width, page.rect.height)
                    dpi = min(200, int(4800 * 72 / longest))
                    if dpi < 1:
                        raise ValueError("Page exceeds OCR pixel budget")
                    used_ocr = True
                    pix = page.get_pixmap(dpi=dpi)
                    ocr_text = _run_ocr_on_image_bytes(pix.tobytes("png"), scores)
                    if ocr_text and text.casefold() not in ocr_text.casefold():
                        text = (text + "\n" + ocr_text).strip()
                    elif ocr_text:
                        text = ocr_text
                except Exception as exc:  # noqa: BLE001 - contain native parser and OCR errors
                    logger.warning(
                        "OCR fallback failed on PDF page %d: %s",
                        idx,
                        type(exc).__name__,
                    )
                    return ExtractionResult(
                        "failed",
                        total_pages,
                        [],
                        "Could not read a scanned page. Upload a clearer PDF.",
                        True,
                        scores,
                        processed=idx - 1,
                    )
            if text:
                pages.append({"page": idx, "text": text})

        if not pages:
            return ExtractionResult(
                extraction_status="empty",
                page_count=total_pages,
                pages=[],
                error_detail="No readable text found in PDF.",
                ocr=used_ocr,
                scores=scores,
            )

        return ExtractionResult(
            extraction_status="completed",
            page_count=total_pages,
            pages=pages,
            ocr=used_ocr,
            scores=scores,
        )
    except Exception as exc:  # noqa: BLE001 - contain native parser and OCR errors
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
    except Exception as exc:  # noqa: BLE001 - contain native parser and OCR errors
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
                cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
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
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        logger.warning("Image validation failed: %s", type(exc).__name__)
        return ExtractionResult(
            extraction_status="failed",
            page_count=0,
            pages=[],
            error_detail="Corrupted or unreadable image file.",
        )
    try:
        scores = []
        text = _run_ocr_on_image_bytes(raw_bytes, scores)
    except Exception as exc:  # noqa: BLE001 - contain native parser and OCR errors
        logger.warning("Unexpected OCR failure: %s", type(exc).__name__)
        return ExtractionResult(
            extraction_status="failed",
            page_count=0,
            pages=[],
            error_detail="Image OCR extraction failed. Retry or upload a PDF.",
            ocr=True,
        )

    if not text:
        return ExtractionResult(
            extraction_status="empty",
            page_count=1,
            pages=[],
            error_detail="We could not clearly read the text in this image. Upload a clearer image or PDF.",
            ocr=True,
        )

    return ExtractionResult(
        extraction_status="completed",
        page_count=1,
        pages=[{"page": 1, "text": text}],
        ocr=True,
        scores=scores,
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

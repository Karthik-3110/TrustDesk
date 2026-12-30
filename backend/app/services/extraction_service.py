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


def _reading_quality(text, scores):
    """Balance recognition confidence with coverage and plausible word boundaries."""
    words = re.findall(r"[^\W\d_]+", text)
    if not words or not scores:
        return 0.0
    letters = sum(map(len, words))
    readable = sum(len(w) for w in words if 1 < len(w) <= 22)
    return (
        0.50 * np.mean(scores)
        + 0.30 * readable / letters
        + 0.12 * min(letters / 60, 1)
        + 0.08 * min(len(words) / 10, 1)
    )


def _alternative_readings(image, recognize, text, confidence):
    import cv2

    gray = np.asarray(ImageOps.autocontrast(image.convert("L")))
    if np.ptp(gray) < 5:
        return
    # Correct small, consistent text line slopes only. Large rotations are
    # handled separately from EXIF and RapidOCR's 180-degree line classifier.
    edges = cv2.Canny(gray, 60, 160)
    segments = cv2.HoughLinesP(
        edges,
        1,
        np.pi / 360,
        50,
        minLineLength=max(40, gray.shape[1] // 10),
        maxLineGap=12,
    )
    if segments is not None:
        angles = [
            np.degrees(np.arctan2(y2 - y1, x2 - x1))
            for x1, y1, x2, y2 in segments.reshape(-1, 4)
        ]
        slopes = [x for x in angles if abs(x) < 8]
        if len(slopes) >= 3 and abs(np.median(slopes)) > 0.5:
            h, w = gray.shape
            matrix = cv2.getRotationMatrix2D(
                (w / 2, h / 2), float(np.median(slopes)), 1
            )
            gray = cv2.warpAffine(gray, matrix, (w, h), borderValue=255)
    if not text or (confidence and np.mean(confidence) < 0.65):
        yield recognize(image.transpose(Image.Transpose.ROTATE_90))
    if min(gray.shape) >= 32:
        denoised = cv2.medianBlur(gray, 3)
        mask = cv2.adaptiveThreshold(
            denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 35, 9
        )
        yield recognize(Image.fromarray(mask).convert("RGB"))


def _run_ocr_on_image_bytes(image_bytes, scores, readings):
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
    candidates = [(text, confidence.copy())]
    if len(text.split()) < 6 or (confidence and min(confidence) < 0.65):
        extra, alternate = recognize(
            ImageOps.autocontrast(image.convert("L")).convert("RGB")
        )
        candidates.append((extra, alternate))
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

    # Keep the original mandatory screening input intact. Alternatives are
    # advisory and never replace the text used by the security pipeline.
    def rank(item):
        return _reading_quality(*item)

    best = max(candidates, key=rank)
    if rank(best) < 0.80 or (confidence and np.mean(confidence) < 0.65):
        try:
            if len(candidates) == 1:
                gray = ImageOps.autocontrast(image.convert("L")).convert("RGB")
                alternate = recognize(gray)
                if rank(alternate) > rank(best):
                    best = alternate
            for candidate in (
                _alternative_readings(image, recognize, *best)
                if rank(best) < 0.80
                else ()
            ):
                if rank(candidate) > rank(best):
                    best = candidate
                if rank(best) >= 0.90:
                    break
        except Exception as exc:  # noqa: BLE001 - optional preprocessing cannot invalidate the primary reading
            logger.warning("Optional OCR pass unavailable (%s)", type(exc).__name__)
    if not text and best[0]:
        # A previously unreadable page must still go through mandatory checks.
        text, confidence = best
    readings.append(best)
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

    def classification_text(self):
        return "\n".join(p.get("reading", p["text"]) for p in self.pages)

    def classification_quality(self):
        scores = [s for p in self.pages for s in p.get("reading_scores", [])]
        return "LOW_QUALITY" if scores and np.mean(scores) < 0.65 else "COMPLETED"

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
            readings = []
            text = (page.get_text("text") or "").strip()
            native = text
            if len(text) < 25 or text.count("\ufffd") > len(text) * 0.05:
                try:
                    longest = max(page.rect.width, page.rect.height)
                    dpi = min(200, int(4800 * 72 / longest))
                    if dpi < 1:
                        raise ValueError("Page exceeds OCR pixel budget")
                    used_ocr = True
                    pix = page.get_pixmap(dpi=dpi)
                    ocr_text = _run_ocr_on_image_bytes(
                        pix.tobytes("png"), scores, readings
                    )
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
                item = {"page": idx, "text": text}
                if readings and readings[0][0]:
                    reading, confidence = readings[0]
                    if native and native.casefold() not in reading.casefold():
                        reading = native + "\n" + reading
                    item.update(reading=reading, reading_scores=confidence)
                pages.append(item)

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
        readings = []
        text = _run_ocr_on_image_bytes(raw_bytes, scores, readings)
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
        pages=[
            {
                "page": 1,
                "text": text,
                "reading": readings[0][0],
                "reading_scores": readings[0][1],
            }
        ],
        ocr=True,
        scores=scores,
    )


def chunk_extracted_pages(pages, *, chunk_size, overlap):
    """Fixed character windows within each whitespace-normalized page."""
    chunks = []
    for page in pages:
        text = " ".join(page["text"].split())
        if not text:
            raise ValueError("Unreadable page")
        for start in range(0, len(text), chunk_size - overlap):
            chunks.append(
                {
                    "page": page["page"],
                    "chunk_index": len(chunks),
                    "text": text[start : start + chunk_size],
                }
            )
            if start + chunk_size >= len(text):
                break
    return chunks

import io
import os
import re
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile

import docx
import magic
import pymupdf
from fastapi import HTTPException
from PIL import Image

from app.core.config import settings
from app.services.extraction_service import (
    canonical_mime,
    sanitize_filename,
)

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


def validate_upload(upload):
    name = sanitize_filename(upload.filename)
    ext = Path(name).suffix.lower()
    if len(name) > 240:
        raise HTTPException(422, "Shorten the filename to 240 characters or fewer.")
    if ext not in MIME:
        raise HTTPException(
            415, "Use a PDF, DOCX, PNG, JPG, JPEG, WEBP, BMP or TIFF file."
        )
    data = upload.file.read(settings.max_upload_bytes + 1)
    if not data:
        raise HTTPException(400, "The file is empty.")
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(
            413,
            f"File exceeds the {settings.max_upload_bytes / 1024**2:g} MiB upload limit.",
        )
    declared = canonical_mime(upload.content_type)
    allowed = {"", "application/octet-stream", MIME[ext]}
    if ext == ".docx":
        allowed.update(("application/zip", "application/x-zip-compressed"))
    if declared not in allowed:
        raise HTTPException(415, "The declared file type does not match the extension.")
    detect(data, ext)
    return name, ext, data


@lru_cache(maxsize=1)
def detector():
    # The Windows DLL opens its database with ANSI fopen. Avoid Unicode checkout prefixes.
    database = None
    if os.name == "nt":
        database = os.path.relpath(
            Path(magic.__file__).parent / "libmagic" / "magic.mgc"
        )
    return magic.Magic(mime=True, magic_file=database)


def detect(data, ext):
    try:
        actual = canonical_mime(detector().from_buffer(data[:65536]))
    except Exception as exc:
        raise HTTPException(
            503, "File verification is unavailable. Retry later."
        ) from exc
    allowed = {MIME[ext]}
    if ext == ".docx" and data.startswith(b"PK\x03\x04"):
        # Windows libmagic can return generic binary for OOXML. Always validate its ZIP parts.
        allowed.add("application/octet-stream")
        allowed.update(
            ["application/zip", "application/x-zip", "application/x-zip-compressed"]
        )
    if ext == ".bmp":
        allowed.add("image/x-ms-bmp")
    if actual not in allowed or (ext == ".pdf" and not data.startswith(b"%PDF-")):
        raise HTTPException(
            415, f"The selected file is not a valid {ext[1:].upper()} document."
        )
    return actual


def structure(data, ext):
    try:
        if ext == ".pdf":
            with pymupdf.open(stream=data, filetype="pdf") as pdf:
                if pdf.needs_pass or pdf.xref_get_key(-1, "Encrypt")[0] != "null":
                    raise HTTPException(
                        415,
                        "This document is password-protected. Upload an unlocked copy.",
                    )
                if (
                    pdf.is_repaired
                    or not 0 < len(pdf) <= settings.max_document_pages
                    or pdf.xref_length() > 50000
                ):
                    raise ValueError()
                for i in range(1, pdf.xref_length()):
                    if re.search(
                        r"/(?:JavaScript|JS|Launch|EmbeddedFile|RichMedia)\b",
                        pdf.xref_object(i),
                    ):
                        raise ValueError()
        elif ext == ".docx":
            with ZipFile(io.BytesIO(data)) as z:
                items = z.infolist()
                if (
                    len(items) > 2000
                    or len(set(z.namelist())) != len(items)
                    or not {"[Content_Types].xml", "word/document.xml", "_rels/.rels"}
                    <= set(z.namelist())
                    or sum(i.file_size for i in items) > 64 * 1024**2
                    or any(
                        i.flag_bits & 1
                        or i.file_size > 24 * 1024**2
                        or i.filename.lower().endswith("vbaproject.bin")
                        for i in items
                    )
                    or b"macroenabled" in z.read("[Content_Types].xml").lower()
                    or z.testzip()
                ):
                    raise ValueError()
            docx.Document(io.BytesIO(data))
        else:
            fmt = "JPEG" if ext in (".jpg", ".jpeg") else ext[1:].upper()
            with Image.open(io.BytesIO(data), formats=[fmt]) as image:
                if (
                    image.mode == "I"
                    or image.width * image.height > 24000000
                    or max(image.size) > 16000
                    or getattr(image, "n_frames", 1) != 1
                ):
                    raise ValueError()
                image.verify()
            with Image.open(io.BytesIO(data), formats=[fmt]) as image:
                image.load()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            415,
            "Invalid or damaged document. Check page, image and active content limits.",
        ) from exc

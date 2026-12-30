import hashlib
import logging
import os
import uuid
from pathlib import Path

from fastapi import HTTPException

from app.core.config import settings

logger = logging.getLogger(__name__)
STORAGE_ROOT = Path(
    os.getenv("TRUSTDESK_STORAGE_ROOT", settings.backend_dir / "storage" / "documents")
).resolve()


def _ensure_root() -> Path:
    STORAGE_ROOT.mkdir(parents=True, exist_ok=True)
    return STORAGE_ROOT


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_original(path: Path) -> tuple[bytes, str]:
    """Read a bounded snapshot for rescanning or advisory reclassification."""
    with path.open("rb") as stream:
        data = stream.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(409, "Original unavailable. Upload a replacement.")
    return data, compute_sha256(data)


def save_document_bytes(*, tenant_id: str, extension: str, data: bytes) -> str:
    """
    Persist uploaded bytes under a non-predictable private storage key.
    Never exposes or returns an absolute filesystem path to API consumers.
    """
    safe_tenant = "".join(ch for ch in tenant_id if ch.isalnum() or ch in ("-", "_"))
    ext = extension.lower() if extension.startswith(".") else f".{extension.lower()}"
    if not ext.replace(".", "").isalnum():
        ext = ".bin"

    root = _ensure_root()
    tenant_dir = (root / safe_tenant).resolve()
    if STORAGE_ROOT not in tenant_dir.parents:
        raise ValueError("Invalid tenant storage path.")
    tenant_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{uuid.uuid4().hex}{ext}"
    target = tenant_dir / filename
    if tenant_dir not in target.parents:
        raise ValueError("Invalid target storage path.")

    # Only clean up a partial write after exclusive creation succeeded.
    created = False
    try:
        with open(
            target, "xb", opener=lambda path, flags: os.open(path, flags, 0o600)
        ) as stream:
            created = True
            stream.write(data)
    except OSError:
        if created:
            delete_storage_file(f"{safe_tenant}/{filename}")
        raise
    return f"{safe_tenant}/{filename}"


def resolve_storage_path(storage_key: str | None) -> Path | None:
    """Safely resolve a relative storage key inside STORAGE_ROOT."""
    if not storage_key or ".." in storage_key or storage_key.startswith(("/", "\\")):
        return None
    candidate = (STORAGE_ROOT / storage_key).resolve()
    if STORAGE_ROOT not in candidate.parents:
        return None
    if not candidate.is_file():
        return None
    return candidate


def delete_storage_file(storage_key: str | None) -> None:
    path = resolve_storage_path(storage_key)
    if path is not None:
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("Storage cleanup failed (%s)", type(exc).__name__)

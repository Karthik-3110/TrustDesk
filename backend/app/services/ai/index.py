"""Claim a short transaction, compute outside it, then compare and swap."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.db.ai import Knowledge as K
from app.db.ai import Passage as P
from app.db.database import SessionLocal
from app.db.models import Document, DocumentChunk
from app.services.ai import models
from app.services.ai.access import material
from app.services.extraction_service import extract_text
from app.services.screening_service import _extraction
from app.services.storage_service import read_original, resolve_storage_path


def now():
    return datetime.now(UTC)


def enqueue(db, document_id):
    db.execute(insert(K).values(document_id=document_id).on_conflict_do_nothing())
    return db.query(K).filter_by(document_id=document_id).with_for_update().one()


def stage(db, pages, checksum, *, document_id):
    """Attach the safe extraction only to its own transactional queue entry."""
    db.flush()
    db.query(K).filter_by(document_id=document_id, excluded=False).update(
        {K.pending_pages: {"checksum": checksum, "pages": pages}},
        synchronize_session=False,
    )


def backfill(batch=100, *, repair_only=False):
    from app.db.models import Tenant
    from app.services.ai.access import public_documents

    key = K.document_id
    cursor = None
    while True:
        with SessionLocal.begin() as db:
            q = (
                select(Document.id)
                .join(Tenant, Tenant.id == Document.tenant_id)
                .where(
                    public_documents(True),
                    Document.organization_id == Tenant.organization_id,
                )
                .order_by(Document.id)
                .limit(batch)
            )
            if cursor is not None:
                q = q.where(Document.id > cursor)
            ids = list(db.scalars(q))
            if not ids:
                break
            db.execute(
                insert(K).values([{key.key: i} for i in ids]).on_conflict_do_nothing()
            )
            db.query(K).filter(
                key.in_(ids),
                ~K.excluded,
                or_(
                    K.status == "NOT_INDEXED"
                    if repair_only
                    else K.status.in_(["NOT_INDEXED", "FAILED", "RESTRICTED"]),
                    (K.status == "READY")
                    & ~select(P.id)
                    .where(
                        P.index_id == K.id,
                        P.policy == models.POLICY,
                        P.model == models.MODEL,
                    )
                    .exists(),
                ),
            ).update(
                {"status": "QUEUED", "attempts": 0, "due": now(), "error": None},
                synchronize_session=False,
            )
            cursor = ids[-1]


def pages(meta, checksum, key, pending=None):
    pdf = key.lower().endswith(".pdf")
    if pending and pending["checksum"] == checksum:
        return [(p["page"] if pdf else None, p["text"]) for p in pending["pages"]]
    if meta.get("version_id"):
        with SessionLocal() as db:
            rows = (
                db.query(DocumentChunk)
                .filter_by(
                    document_id=meta["document_id"],
                    version_id=meta["version_id"],
                    tenant_id=meta["tenant_id"],
                )
                .order_by(DocumentChunk.chunk_index)
                .all()
            )
            by_page = {}
            for row in rows:
                old = by_page.get(row.page_number, "")
                if old and old[-100:] != row.content[:100]:
                    break
                by_page[row.page_number] = (
                    old + row.content[100:] if old else row.content
                )
            else:
                if (
                    by_page
                    and len(rows) == db.get(Document, meta["document_id"]).chunk_count
                ):
                    return [(i if pdf else None, text) for i, text in by_page.items()]
    path = resolve_storage_path(key)
    if not path:
        raise FileNotFoundError
    data, actual = read_original(path)
    if checksum != actual:
        raise ValueError("Original changed")
    with _extraction:
        result = extract_text(data, path.suffix.lower())
    if result.extraction_status != "completed":
        raise ValueError("Extraction failed")
    return [(p["page"] if pdf else None, p["text"]) for p in result.pages]


def work(job_id=None):
    with SessionLocal.begin() as db:
        q = db.query(K).filter(
            K.document_id.isnot(None),
            K.status.in_(["QUEUED", "PROCESSING", "OUTDATED"]),
            K.due <= func.now(),
        )
        if job_id:
            q = q.filter_by(id=job_id)
        k = q.order_by(K.due).with_for_update(skip_locked=True).first()
        if not k:
            return False
        if k.attempts >= 3:
            k.status, k.error = "FAILED", "Worker interrupted"
            return True
        k.status = "PROCESSING"
        k.attempts += 1
        k.lease = lease = uuid4()
        k.due = now() + timedelta(minutes=20)
        key = k.id
    try:
        with SessionLocal() as db:
            k = db.get(K, key)
            if not k or k.lease != lease:
                return True
            pending = k.pending_pages
            source = None if k.excluded else material(db, k)
            signature = models.digest(str((source, models.MODEL, models.POLICY)))
            unchanged = (
                source
                and signature == k.signature
                and db.query(P.id).filter_by(index_id=key).first()
            )
        if source and not unchanged:
            pieces = list(models.chunks(pages(*source, pending)))
            if not pieces:
                raise ValueError("No readable passages")
            vectors = models.embed([c["content"] for c in pieces])
        with SessionLocal.begin() as db:
            k = db.query(K).filter_by(id=key, lease=lease).with_for_update().first()
            if not k:
                return True
            if not source or k.excluded or material(db, k) != source:
                db.query(P).filter_by(index_id=key).delete()
                k.status, k.signature = "RESTRICTED", None
            else:
                if not unchanged:
                    db.query(P).filter_by(index_id=key).delete()
                    db.add_all(
                        P(
                            **source[0],
                            **item,
                            index_id=key,
                            position=i,
                            embedding=vectors[i],
                            model=models.MODEL,
                            policy=models.POLICY,
                        )
                        for i, item in enumerate(pieces)
                    )
                    k.indexed = now()
                k.status, k.signature = "READY", signature
            k.error = k.lease = k.pending_pages = None
    except Exception as exc:  # noqa: BLE001 - isolate failure and never expose exception text
        with SessionLocal.begin() as db:
            k = db.query(K).filter_by(id=key, lease=lease).with_for_update().first()
            if k:
                k.status = "FAILED" if k.attempts >= 3 else "QUEUED"
                if k.status == "FAILED":
                    k.pending_pages = None
                k.error = type(exc).__name__
                k.due = now() + timedelta(seconds=5**k.attempts)
                k.lease = None
    return True


async def serve(stop):
    """Cooperative worker for single-service deployments. Finish any active lease on shutdown."""
    repair = True
    while not stop.is_set():
        try:
            if repair:
                await asyncio.to_thread(backfill, repair_only=True)
                repair = False
            if await asyncio.to_thread(work):
                continue
        except SQLAlchemyError as exc:
            logging.getLogger("trustdesk.ai").warning(
                "Index queue unavailable (%s)", type(exc).__name__
            )
        try:
            await asyncio.wait_for(stop.wait(), timeout=3)
        except TimeoutError:
            continue

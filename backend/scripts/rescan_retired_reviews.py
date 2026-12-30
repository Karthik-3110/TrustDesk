"""Run from the backend as a database operator after the data migration."""

import argparse

from sqlalchemy import select
from fastapi import HTTPException

from app.db.database import SessionLocal
from app.db.models import Document, DocumentVersion
from app.services.document_classifier import classifier
from app.services.document_service import store_rescan
from app.services.screening_service import rescreen
from app.services.sentinel_service import sentinel_service


def refresh(db, vid):
    version = db.get(DocumentVersion, vid)
    old = version.security_report
    if not old.get("needs_policy_rescan"):
        return
    tid, did = version.tenant_id, version.document_id
    doc = db.get(Document, did)
    if (
        doc.tenant_id != tid
        or version.is_current_published
        or (doc.current_version_id == vid and doc.publication_status == "published")
    ):
        raise RuntimeError("Unexpected document state")
    stamp = doc.updated_at
    report = {
        k: old[k]
        for k in ("requested_login", "requested_download", "expected_type")
        if k in old
    }
    report["purpose"] = (
        "external" if doc.origin == "external" else doc.intended_visibility
    )
    result, chunks = rescreen(db, version, report, "policy-migration")
    doc = db.query(Document).filter_by(id=did, tenant_id=tid).with_for_update().one()
    version = (
        db.query(DocumentVersion)
        .filter_by(id=vid, tenant_id=tid, document_id=did)
        .with_for_update()
        .one()
    )
    if (
        doc.updated_at != stamp
        or version.security_report != old
        or version.is_current_published
    ):
        raise RuntimeError("Version changed while screening")
    peers = (
        db.query(DocumentVersion)
        .filter_by(tenant_id=tid, checksum_sha256=report["sha256"])
        .filter(DocumentVersion.id != vid)
    )
    report["duplicate"] = (
        "UNCHANGED"
        if peers.filter_by(document_id=did).first()
        else "ORGANIZATION"
        if peers.first()
        else "NONE"
    )
    if report["processing_status"] in ("FAILED", "PENDING"):
        raise RuntimeError(
            "Mandatory checks incomplete. Retry after restoring the scanners."
        )
    store_rescan(db, version, report, result, chunks, doc.origin)
    if doc.current_version_id == vid:
        for key, value in result.items():
            setattr(doc, key, value)
        doc.scanned_at = version.screened_at
    db.commit()
    print(did, report["security_status"], report["final_decision"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    with SessionLocal() as db:
        versions = db.execute(
            select(DocumentVersion.id, DocumentVersion.document_id).where(
                DocumentVersion.security_report["needs_policy_rescan"]
                .as_boolean()
                .is_(True)
            )
        ).all()
        db.rollback()
        print("Pending versions:", len(versions))
        if not args.apply or not versions:
            return
        sentinel_service.load_model()
        if not sentinel_service.is_loaded:
            raise SystemExit("Sentinel is unavailable")
        classifier.load()
        failed = 0
        for vid, did in versions:
            try:
                refresh(db, vid)
            except (RuntimeError, HTTPException, OSError) as exc:
                db.rollback()
                print(did, "remains restricted", type(exc).__name__)
                failed += 1
        if failed:
            raise SystemExit(1)


if __name__ == "__main__":
    main()

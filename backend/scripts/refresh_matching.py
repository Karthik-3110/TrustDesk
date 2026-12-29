"""Dry run by default. Process active requests and current cleared files only."""

import argparse

from fastapi import HTTPException

from app.db.database import SessionLocal
from app.db.models import Attachment, AuditLog, DocumentRequest, Submission
from app.services import document_matching as matching
from app.services.document_classifier import classifier, current
from app.services.document_evidence import suggestions


def run(apply=False):
    counts = {"requirements": 0, "ambiguous": 0, "classifications": 0, "skipped": 0}
    if apply:
        classifier.load()
        if classifier.model is None:
            raise RuntimeError("Classifier unavailable")
    with SessionLocal() as db:
        ids = [
            x
            for (x,) in db.query(DocumentRequest.id).filter(
                DocumentRequest.status.in_(["OPEN", "PAUSED", "DRAFT"])
            )
        ]
        db.rollback()
        for rid in ids:
            r = db.query(DocumentRequest).filter_by(id=rid).with_for_update().first()
            if not r or r.status not in ("OPEN", "PAUSED", "DRAFT"):
                db.rollback()
                continue
            for i, req in enumerate(r.spec["requirements"]):
                if req.get("expected_type"):
                    continue
                options = suggestions(req["name"])
                if len(options) == 1:
                    counts["requirements"] += 1
                    if apply:
                        matching.correct(db, r, i, options[0])
                elif len(options) > 1:
                    counts["ambiguous"] += 1
            db.commit()
            files = [
                fid
                for (fid,) in db.query(Attachment.id)
                .join(Submission)
                .filter(
                    Submission.request_id == rid,
                    Submission.status.notin_(matching.FINAL),
                    Attachment.current,
                )
            ]
            for fid in files:
                file = db.get(Attachment, fid)
                if (
                    not file
                    or not matching.eligible(file)
                    or current(file.security_report["classification"])
                ):
                    continue
                expected = (
                    db.get(DocumentRequest, rid)
                    .spec["requirements"][file.requirement]
                    .get("expected_type")
                )
                if apply:
                    stamp = file.checksum_sha256, file.screened_at
                    try:
                        result = matching.recompute(db, file, expected)
                    except HTTPException:
                        db.rollback()
                        counts["skipped"] += 1
                        continue
                    row = (
                        db.query(DocumentRequest, Submission, Attachment)
                        .join(Submission, Submission.request_id == DocumentRequest.id)
                        .join(Attachment, Attachment.submission_id == Submission.id)
                        .filter(
                            DocumentRequest.id == rid,
                            Attachment.id == fid,
                            Submission.status.notin_(matching.FINAL),
                        )
                        .populate_existing()
                        .with_for_update()
                        .first()
                    )
                    if (
                        not row
                        or not matching.eligible(row[2])
                        or stamp != (row[2].checksum_sha256, row[2].screened_at)
                        or expected
                        != row[0]
                        .spec["requirements"][row[2].requirement]
                        .get("expected_type")
                    ):
                        db.rollback()
                        counts["skipped"] += 1
                        continue
                    matching.replace_result(row[2], result)
                    db.add(
                        AuditLog(
                            tenant_id=row[0].tenant_id,
                            action="exchange.classification_refreshed",
                            entity_type="submission",
                            entity_id=f"S{row[1].id:03d}",
                            details={
                                "source": "maintenance",
                                "policy": result["policy_version"],
                            },
                        )
                    )
                    db.commit()
                counts["classifications"] += 1
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    print(run(parser.parse_args().apply))

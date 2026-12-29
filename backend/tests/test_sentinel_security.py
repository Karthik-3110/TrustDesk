"""Use the isolated test database and real engines except explicit failure injections."""

import io
import json
from types import SimpleNamespace
from unittest.mock import Mock

import docx
import pytest
from fastapi import HTTPException
from PIL import Image
from test_document_workflows import pdf
from test_document_workflows import workspace as workspace  # noqa: PLC0414
from test_exchange import action, draft, publish, upload
from test_exchange import flow as flow  # noqa: PLC0414

from app.core.config import settings
from app.services import malware, privacy
from app.services.document_classifier import Classifier, classifier
from app.services.file_validation import detect, structure, validate_upload
from app.services.risk_engine import decide
from app.services.screening_service import cache_key
from app.services.sentinel_v2_service import sentinel_v2_service
from app.services.storage_service import compute_sha256


def test_real_engines(workspace, monkeypatch):
    assert sentinel_v2_service.is_loaded
    assert set(map(str, classifier.model.classes_)) == set(classifier.labels)
    assert classifier.classify("", "RESUME")["confidence"] is None
    text = "Annual leave policy for staff. Employees receive twenty days of annual leave."
    out = classifier.classify(text, "RESUME")
    assert len(out["top_predictions"]) == 3
    assert out["match_status"] == "UNCERTAIN"
    monkeypatch.setattr(settings, "document_classifier_confidence_threshold", 0)
    # Matching now requires separation from the runner-up as well.
    monkeypatch.setattr(settings, "classification_margin", 0)
    assert classifier.classify(text, out["predicted_type"])["match_status"] == "MATCH"
    other = "RESUME" if out["predicted_type"] != "RESUME" else "OTHER"
    assert classifier.classify(text, other)["match_status"] == "MISMATCH"
    monkeypatch.setattr(settings, "document_classifier_model_path", "missing.joblib")
    missing = Classifier()
    missing.load()
    assert missing.classify(text)["match_status"] == "UNAVAILABLE"
    assert sentinel_v2_service.is_loaded
    findings = privacy.detect(
        "Email alice@example.com phone +91 9876543210 PAN ABCPD1234E Aadhaar 2345 6789 1234"
    )
    assert {x["type"] for x in findings["categories"]} >= {
        "PHONE_NUMBER",
        "EMAIL_ADDRESS",
        "IN_PAN",
        "IN_AADHAAR",
    }
    assert "alice" not in json.dumps(findings)


def test_real_clamav():
    assert malware.health()["ready"]
    assert malware.scan(b"example file")["status"] == "CLEAN"
    # Standard harmless EICAR fixture exists only in memory.
    fixture = bytes.fromhex(
        "58354f2150254041505b345c505a58353428505e2937434329377d2445494341522d5354414e444152442d414e544956495255532d544553542d46494c452124482b482a"
    )
    assert malware.scan(fixture)["status"] == "INFECTED"


def test_malware_failure(monkeypatch):
    monkeypatch.setattr(malware, "health", lambda: {"ready": True})
    for reply in ("stream: OK", "stream: ", "stream: ExceededMax FOUND"):
        monkeypatch.setattr(
            malware, "client", lambda *_, reply=reply: Mock(instream=Mock(return_value=reply))
        )
        assert malware.scan(b"unread")["status"] == "ERROR"
    monkeypatch.setattr(malware, "client", Mock(side_effect=TimeoutError))
    assert malware.scan(b"data")["status"] == "ERROR"


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP", "BMP", "TIFF", "DOCX"])
def test_formats(fmt):
    buf = io.BytesIO()
    if fmt == "DOCX":
        docx.Document().save(buf)
    else:
        Image.new("RGB", (36, 36)).save(buf, fmt)
    data = buf.getvalue()
    detect(data, "." + fmt.lower())
    structure(data, "." + fmt.lower())
    with pytest.raises(HTTPException):
        detect(data, ".pdf")


def test_invalid(monkeypatch):
    for data, ext in [
        (b"PK\x03\x04junk", ".docx"),
        (pdf("Protected", True), ".pdf"),
        (b"%PDF-1.4", ".pdf"),
    ]:
        with pytest.raises(HTTPException):
            structure(data, ext)
    buf = io.BytesIO()
    Image.new("RGB", (18000, 1)).save(buf, "PNG")
    with pytest.raises(HTTPException):
        structure(buf.getvalue(), ".png")
    monkeypatch.setattr(settings, "max_upload_bytes", 10)
    for data in [b"", b"12345678901"]:
        with pytest.raises(HTTPException):
            validate_upload(
                SimpleNamespace(
                    filename="sample.pdf", file=io.BytesIO(data), content_type="application/pdf"
                )
            )


def test_policy_and_cache():
    r = {
        "sha256": compute_sha256(b"a"),
        "malware": {"version": "a", "signature": 1, "status": "CLEAN"},
        "classification": {"match_status": "MISMATCH"},
        "privacy": {"status": "REVIEW"},
        "sentinel": {"scan_status": "safe", "model_version": "v2"},
        "purpose": "external",
        "validation": "VALID",
        "extraction": "completed",
        "duplicate": "NONE",
    }
    assert r["sha256"] == compute_sha256(b"a") != compute_sha256(b"b")
    k = cache_key("one", r)
    assert k != cache_key("two", r)
    r["malware"]["signature"] = 2
    assert k != cache_key("one", r)
    assert decide(r)["submission_eligible"] and r["final_decision"] == "BUSINESS_REVIEW"
    r.update(purpose="public")
    assert decide(r)["final_decision"] == "PRIVACY_REVIEW"
    r["sentinel"]["scan_status"] = "suspicious"
    assert decide(r)["final_decision"] == "RESTRICTED_SECURITY_REVIEW"
    r["malware"]["status"] = "INFECTED"
    assert decide(r)["final_decision"] == "QUARANTINE"


def test_reports_and_retry(workspace, monkeypatch):
    api, h, org = workspace
    base = "/api/organizations/" + org["organization_id"]
    owner = h["owner"]
    files = {
        "file": (
            "annual.pdf",
            pdf("Annual leave policy for staff. Employees receive twenty days of annual leave."),
            "application/pdf",
        )
    }
    with monkeypatch.context() as patch:
        patch.setattr(malware, "scan", lambda data: {"status": "UNAVAILABLE"})
        doc = api.post(base + "/documents/upload", headers=owner, files=files).json()
    path = base + "/documents/" + doc["document_id"]
    assert api.get(path + "/preview", headers=owner).status_code == 403
    for role in ("member", "stranger"):
        assert api.get(path + "/security-report", headers=h[role]).status_code == 403
    assert (
        api.get(path + "/security-report", headers=owner).json()["report"]["processing_status"]
        == "PENDING"
    )
    result = api.post(path + "/rescan", headers=owner)
    assert result.json()["security_status"] == "CLEARED", result.text
    monkeypatch.setattr(malware, "scan", lambda data: {"status": "INFECTED"})
    assert api.post(path + "/rescan", headers=owner).json()["final_decision"] == "QUARANTINE"
    assert api.get(path + "/preview", headers=owner).status_code == 403
    overview = api.get(base + "/security/overview?incidents=true", headers=owner)
    assert overview.json()["metrics"]["malware"] == 1, overview.text
    assert api.get("/api/superadmin/security/health", headers=owner).status_code in (401, 403)
    health = api.get("/api/superadmin/security/health", headers=h["platform"])
    assert health.json()["incidents"] >= 1 and "sha256" not in health.text


def test_application_reports(flow, monkeypatch):
    c, p, b = flow
    b["requirements"][0]["expected_type"] = "RESUME"
    mine = draft(c, publish(c, p, b))
    with monkeypatch.context() as patch:
        patch.setattr(malware, "scan", lambda data: {"status": "UNAVAILABLE"})
        assert upload(c, mine)["security"] == "FAILED"
    first = c(mine, "guest")["files"][0]
    c(mine + "/files/" + str(first["id"]) + "/rescan", "guest", {})
    upload(c, mine, idx=1)
    files = c(mine, "guest")["files"]
    assert files[0]["validation"]["expected_type"] == "RESUME"
    assert files[1]["validation"]["duplicate"] == "APPLICATION"
    assert "report" not in files[0] and "sha256" not in json.dumps(files)
    action(c, mine, "submit", "guest", confirm=True)
    incoming = p + "/incoming/" + mine.split("/")[-1]
    assert c(incoming)["files"][0]["report"]["malware"]["status"] == "CLEAN"
    c(incoming, "member", status=403)


def test_public_privacy_confirmation(flow):
    c, p, _ = flow
    base = p.replace("/exchange", "") + "/documents"

    def send(text):
        return c(
            base + "/upload",
            data={
                "intended_visibility": "public",
                "public_title": "Contact",
                "public_description": "Directory information",
            },
            files={"file": ("contact.pdf", pdf(text), "application/pdf")},
        )

    doc = send("Employee contact information. For questions contact alice@example.com today.")
    assert doc["intended_visibility"] == "public" and doc["publication_status"] != "published"
    path = base + "/" + doc["document_id"]
    report = c(path + "/security-report")
    assert report["report"]["final_decision"] == "PRIVACY_REVIEW"
    assert "alice@example.com" not in json.dumps(report)
    c(path + "/rescan?confirm_privacy=true", body={}, status=403)
    approved = c(path + "/rescan?confirm_privacy=true&version=" + report["version_id"], body={})
    assert approved["publication_eligible"]
    assert c(path)["publication_status"] == "published"
    private = send("Employee payroll registration form. PAN ABCPD1234E for internal use only.")
    path = base + "/" + private["document_id"]
    assert private["publication_status"] != "published"
    c(
        path + "/rescan?confirm_privacy=true&version=" + private["current_version_id"],
        body={},
        status=403,
    )


def test_legacy_review_retry(flow, monkeypatch):
    from app.db.database import SessionLocal
    from app.db.models import Attachment

    c, p, b = flow
    mine = draft(c, publish(c, p, b))
    upload(c, mine)
    action(c, mine, "submit", "guest", confirm=True)
    incoming = p + "/incoming/" + mine.split("/")[-1]
    fid = c(incoming)["files"][0]["id"]
    with SessionLocal.begin() as db:
        db.get(Attachment, fid).security_report = None
    path = incoming + f"/files/{fid}/rescan"
    c(path, "member", {}, 403)
    with monkeypatch.context() as patch:
        patch.setattr(malware, "scan", lambda data: {"status": "UNAVAILABLE"})
        assert c(path, body={})["processing_status"] == "PENDING"
    assert c(path, body={})["submission_eligible"]
    assert c(incoming)["files"][0]["version"] == 1
    c(path, body={}, status=409)


def test_stale_version(workspace, monkeypatch):
    from datetime import UTC, datetime

    from app.db.database import SessionLocal
    from app.db.models import Document

    api, h, org = workspace
    base = "/api/organizations/" + org["organization_id"] + "/documents"
    owner = h["owner"]
    files = {
        "file": (
            "annual.pdf",
            pdf("Annual leave policy for staff. Employees receive twenty days of annual leave."),
            "application/pdf",
        )
    }
    doc = api.post(base + "/upload", headers=owner, files=files).json()
    path = base + "/" + doc["document_id"]

    def change_during_scan(data):
        with SessionLocal.begin() as db:
            db.get(Document, doc["document_id"]).updated_at = datetime.now(UTC)
        return {"status": "UNAVAILABLE"}

    monkeypatch.setattr(malware, "scan", change_during_scan)
    assert api.post(path + "/versions", headers=owner, files=files).status_code == 409
    assert len(api.get(path + "/versions", headers=owner).json()) == 1

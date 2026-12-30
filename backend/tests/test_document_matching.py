"""Synthetic samples. Only distribution tests stub predict_proba."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from test_document_workflows import workspace as workspace  # noqa: PLC0414
from test_exchange import action, draft, publish, upload
from test_exchange import flow as flow  # noqa: PLC0414

from app.db.database import SessionLocal
from app.db.models import Attachment
from app.services.document_classifier import Classifier, classifier, match
from app.services.document_evidence import analyze, suggestions, supported
from app.services.document_matching import resolve
from app.services.risk_engine import decide

STUDENT = """EDUCATION
Bachelor of Science in Engineering
SKILLS
Web design and development
PROJECTS
Built a web application
ACHIEVEMENTS
Course participation and certificate descriptions"""
SAMPLES = {
    "RESUME": STUDENT,
    "MARKSHEET": "Academic transcript and semester examination results. Subject code Credits Grade points SGPA Marks obtained",
    "CERTIFICATE": "Education center. Certificate of achievement. This is to certify the participant has successfully completed the course.",
    "OFFER_LETTER": "Offer of employment. Joining date in August. Annual salary and reporting manager. Probation period.",
    "COVER_LETTER": "Dear hiring manager, I am applying for the role. My experience includes technical skills. Thank you for considering my application. Sincerely",
    "INVOICE": "Tax invoice. Invoice number 42. Billing address and contact details. Quantity Unit price Subtotal Grand total Payment terms",
    "POLICY": "Employee policy\n1. Purpose\n2. Scope\n3. Responsibilities\nEmployees must update their technical skills and education annually.\nCompliance",
}


@pytest.mark.parametrize(
    "name,category",
    [
        ("resume upload pdf/ docs", "RESUME"),
        ("Latest CV", "RESUME"),
        ("  CURRICULUM   VITAE.docx", "RESUME"),
        ("Latest C.V.", "RESUME"),
        ("Semester result / pdf", "MARKSHEET"),
        ("Mark-sheet", "MARKSHEET"),
        ("Internship certificate", "CERTIFICATE"),
        ("appointment letter", "OFFER_LETTER"),
        ("Job application letter", "COVER_LETTER"),
        ("Tax invoice", "INVOICE"),
        ("Company guidelines", "POLICY"),
    ],
)
def test_suggestions(name, category):
    assert suggestions(name) == [category]


def test_legacy():
    items = [
        {"name": "Resume"},
        {"name": "Resume", "expected_type": "ANY_TYPE"},
        {"name": "Resume or invoice", "expected_type": None},
        {"name": "presumed eligibility"},
        {"name": "Resume", "expected_type": "OTHER"},
    ]
    assert [x.get("expected_type") for x in resolve(items)] == [
        "RESUME",
        "ANY_TYPE",
        None,
        None,
        "OTHER",
    ]


@pytest.mark.parametrize("category", SAMPLES)
def test_independent_structure(category):
    assert supported(analyze(SAMPLES[category])[0], 3) == [category]


def distribution(text, expected="RESUME", scores=None):
    service = Classifier()
    labels = [
        "RESUME",
        "MARKSHEET",
        "CERTIFICATE",
        "OFFER_LETTER",
        "COVER_LETTER",
        "INVOICE",
        "POLICY",
        "OTHER",
    ]
    model = Mock(classes_=list(range(8)))
    model.predict_proba.return_value = [
        scores or [0.4203, 0.0578, 0.0608, 0.039, 0.1458, 0.0362, 0.0419, 0.1982]
    ]
    model.__getitem__ = Mock(
        return_value=SimpleNamespace(vocabulary_=set(text.lower().split()))
    )
    service.model = model
    service.labels = dict(zip(map(str, range(8)), labels, strict=True))
    return service.classify(text, expected)


def test_regression():
    result = distribution(STUDENT)
    assert result["ml_confidence"] == 0.4203 and result[
        "prediction_margin"
    ] == pytest.approx(0.2221)
    assert result["top_predictions"][1] == {"type": "OTHER", "score": 0.1982}
    assert (
        result["decision_source"] == "ML_AND_STRUCTURE"
        and result["match_status"] == "MATCH"
    )
    for expected, status in (("INVOICE", "MISMATCH"), ("ANY_TYPE", "NOT_APPLICABLE")):
        other = distribution(STUDENT, expected)
        assert other["probabilities"] == result["probabilities"]
        assert (
            other["final_detected_type"] == "RESUME" and other["match_status"] == status
        )
    assert match(result, "CERTIFICATE")["match_status"] == "MISMATCH"
    r = {
        "malware": {"status": "INFECTED"},
        "classification": result,
        "sentinel": {"scan_status": "safe"},
        "purpose": "external",
        "validation": "VALID",
        "extraction": "completed",
        "duplicate": "NONE",
    }
    assert decide(r)["final_decision"] == "QUARANTINE"
    r["malware"]["status"] = "CLEAN"
    r["sentinel"]["scan_status"] = "suspicious"
    assert decide(r)["final_decision"] == "RESTRICTED_SECURITY_REVIEW"


@pytest.mark.parametrize(
    "text",
    [
        "",
        "\ufffd" * 80,
        "Our school provides education and skills for projects in the community.",
        SAMPLES["INVOICE"],
        STUDENT + "\n" + SAMPLES["MARKSHEET"],
    ],
)
def test_insufficient_or_conflicting(text):
    assert distribution(text)["match_status"] == "UNCERTAIN"


def test_contradiction_and_close():
    assert (
        distribution(SAMPLES["INVOICE"], scores=[0.93] + [0.01] * 7)["decision_source"]
        == "CONFLICTING_EVIDENCE"
    )
    assert (
        distribution(STUDENT, scores=[0.35, 0.33, 0.12, 0.04, 0.04, 0.04, 0.04, 0.04])[
            "decision_source"
        ]
        == "CLOSE_PREDICTIONS"
    )


def test_real_model_unchanged():
    classifier.load()
    for category, text in SAMPLES.items():
        out = classifier.classify(text, category)
        original = classifier.model.predict_proba([text])[0]
        assert list(out["probabilities"].values()) == pytest.approx(original)
        assert out["ml_confidence"] == max(original)


def test_save_reload_and_ambiguity(flow):
    c, p, b = flow
    req = b["requirements"][0]
    req["name"] = "resume upload pdf/ docs"
    path = p + "/requests"
    item = path + "/" + str(c(path, body=b)["id"])
    assert c(item)["requirements"][0]["expected_type"] == "RESUME"
    for category in ("INVOICE", "ANY_TYPE"):
        req["expected_type"] = category
        c(item, method="PUT", body=b)
        assert c(item)["requirements"][0]["expected_type"] == category
    req.update(name="Resume or invoice", expected_type=None)
    c(item + "?release=true", method="PUT", body=b, status=422)


def test_refresh_and_history(flow, monkeypatch):
    c, p, b = flow
    url = publish(c, p, b)
    mine = draft(c, url)
    upload(c, mine, name="invoice.pdf")
    first = c(mine, "guest")["files"][0]
    fid = first["id"]
    assert first["validation"]["expected_type"] == "RESUME"
    rid = int(url.split("/")[-1])
    path = p + f"/requests/{rid}/requirements/0/type"
    change = {"previous": "RESUME", "expected_type": "ANY_TYPE"}
    c(path, "member", change, 403, method="PUT")
    with monkeypatch.context() as patch:
        patch.setattr(
            "app.services.document_matching.extract_text_from_file",
            Mock(side_effect=AssertionError),
        )
        c(path, body=change, method="PUT")
        assert (
            c(mine, "guest")["files"][0]["validation"]["match_status"]
            == "NOT_APPLICABLE"
        )
    with SessionLocal.begin() as db:
        d = db.get(Attachment, fid)
        original = d.screened_at, d.checksum_sha256, d.version, d.decision, d.security
        d.security_report = {
            **d.security_report,
            "classification": {
                **d.security_report["classification"],
                "policy_version": "obsolete",
            },
        }
    monkeypatch.setattr("app.services.malware.scan", Mock(side_effect=AssertionError))
    endpoint = mine + f"/files/{fid}/reclassify"
    c(endpoint, "stranger", {}, 404)
    c(endpoint, "guest", {})
    with SessionLocal() as db:
        d = db.get(Attachment, fid)
        assert (
            d.screened_at,
            d.checksum_sha256,
            d.version,
            d.decision,
            d.security,
        ) == original
        assert (
            d.scan["classification_history"][-1]["classification"]["policy_version"]
            == "obsolete"
        )
    action(c, mine, "submit", "guest", confirm=True)
    review = p + "/incoming/" + mine.split("/")[-1]
    action(c, review, "start")
    action(c, review, "accept", file=fid)
    action(c, review, "approve")
    c(path, body={"previous": "ANY_TYPE", "expected_type": "INVOICE"}, method="PUT")
    final = c(mine, "guest")
    assert (
        final["status"] == "APPROVED"
        and final["spec"]["requirements"][0]["expected_type"] == "ANY_TYPE"
    )
    c(endpoint, "guest", {}, 409)
    # Reviewers can update advisory identification without reopening approval.
    with SessionLocal.begin() as db:
        file = db.get(Attachment, fid)
        saved = file.security_report
        file.security_report = {
            **saved,
            "classification": {**saved["classification"], "policy_version": "obsolete"},
        }
        before = file.security_report
    staff_endpoint = review + f"/files/{fid}/reclassify"
    c(staff_endpoint, "member", {}, 403)
    c(staff_endpoint, body={})
    updated = c(review)
    assert updated["status"] == "APPROVED"
    assert updated["files"][0]["decision"] == "ACCEPTED"
    assert updated["files"][0]["validation"]["expected_type"] == "ANY_TYPE"
    assert not updated["files"][0]["refresh_type"]
    with SessionLocal() as db:
        assert db.get(Attachment, fid).security_report == before


def test_certificate_pair():
    scores = [0.0848, 0.07, 0.4268, 0.07, 0.06, 0.06, 0.0617, 0.1667]

    def identify(text, expected="CERTIFICATE"):
        return distribution(text, expected, scores=scores)

    for text in (
        "Certificate of achievement awarded to Taylor Example",
        "Successfully completed the program issued by School Academy",
    ):
        result = identify(text)
        assert result["match_status"] == "MATCH" and result["ml_confidence"] == 0.4268
        assert identify(text, "INVOICE")["match_status"] == "MISMATCH"
        assert (
            identify(text + " " + SAMPLES["INVOICE"])["decision_source"]
            == "CONFLICTING_EVIDENCE"
        )
    for text in (
        "Certificate",
        "Certificate of completion course completion certificate",
        "The certificate was filed with the accounting team",
        "Successfully completed and awarded to Taylor Example",
    ):
        assert identify(text)["match_status"] == "UNCERTAIN"


def test_certificate_specific_defaults_and_independence():
    from app.api.exchange import Requirement

    req = {"name": "Certificate", "mb": 2, "files": 1}
    assert Requirement(**req).formats == ["pdf", "png", "jpg", "jpeg"]
    assert Requirement(**req, formats=["PDF"]).formats == ["pdf"]
    groups, _ = analyze("Course completion certificate ID ABC123")
    assert len(groups["CERTIFICATE"]) == 1
    groups, _ = analyze(
        "Digital achievement badge. Presented to Taylor Example. Issued by Training Academy. Credential ID 101. Course duration 1 day. Authorized signatory. Recipient name: Taylor."
    )
    assert len(groups["CERTIFICATE"]) == 7
    assert not supported({"CERTIFICATE": ["TITLE", "AWARD"]}, 3, {"CERTIFICATE": 3})

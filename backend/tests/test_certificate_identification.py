"""Content-only classification checks with synthetic documents."""

from io import BytesIO

import pymupdf
import pytest
from PIL import Image, ImageDraw

from app.services.document_classifier import classifier
from app.services.extraction_service import extract_text_from_file

EXAMPLES = {
    "short": "Certificate of Merit\nAwarded to Taylor Example",
    "internship": "Internship Certificate\nThis is to certify that Taylor Example has completed a 6 week internship at Example Labs.",
    "online": "Course Completion Certificate\nTaylor Example has successfully completed the course Data Science\nIssued by Online Academy",
    "hackathon": "Certificate of Participation\nProudly presented to Taylor Example\nFor participating in the annual hackathon",
    "training": "Certificate of Training\nPresented to Jordan Sample for outstanding performance in technical training.",
    "attendance": "Certificate of Attendance\nAwarded to Alex Green\nFor attending the annual workshop",
    "award": "Certificate of achievement\nAwarded to Taylor Example\nFor completing the course\nIssued by School Academy",
    "merged": "CERTIFICATE\nOFAPPRECIATION\nThiscertificateisproudlypresentedto\nTaylorExample\nInrecognitionofoutstandingperformance",
    "recognition": "CERTIFICATE OF RECOGNITION\nPresented to Sam Doe\nIn recognition of community service.",
    "accomplishment": "Certificate of Accomplishment\nThis certifies that Jordan Sample has participated in a workshop.",
}
CONTROLS = {
    "RESUME": "PROFESSIONAL EXPERIENCE\nDeveloper at Example Labs\nEDUCATION\nBachelor of Science\nSKILLS\nPython\nPROJECTS\nBuilt a web application\nCERTIFICATIONS\nCertificate of Completion in Python",
    "MARKSHEET": "Academic transcript\nSemester Examination\nSubject code Credits Grade points SGPA Marks obtained\nRoll number 013\nTotal marks 89",
    "INVOICE": "Tax Invoice\nInvoice number 123\nBill to Example Labs\nQuantity Unit price Subtotal Grand total Payment terms\nCertificate of completion fee",
    "POLICY": "Employee policy\nPurpose\nScope\nResponsibilities\nEmployees must submit a certificate of completion.\nCompliance",
    "OFFER_LETTER": "Offer of employment. Joining date in August. Annual salary and reporting manager. Probation period.",
    "COVER_LETTER": "Dear hiring manager, I am applying for the role. My experience includes technical skills. Thank you for considering my application. Sincerely",
}
UNKNOWN = [
    "certificate",
    "Certificate " * 20,
    "Certificate of merit " * 6,
    "This report discusses certificate management for departments.",
    "   ",
    "12345 !!!",
]


@pytest.mark.parametrize("case", EXAMPLES)
def test_certificate(case):
    classifier.load()
    text = EXAMPLES[case]
    out = classifier.classify(text, "CERTIFICATE", ocr=case == "merged")
    assert out["match_status"] == "MATCH", (
        out["decision_source"],
        out["top_predictions"],
        out["evidence_groups"],
    )
    assert (
        classifier.classify(text, "RESUME", ocr=case == "merged")["match_status"]
        == "MISMATCH"
    )


@pytest.mark.parametrize("kind", CONTROLS)
def test_non_certificate(kind):
    classifier.load()
    out = classifier.classify(CONTROLS[kind], "CERTIFICATE")
    assert out["final_detected_type"] == kind and out["match_status"] == "MISMATCH", (
        out["decision_source"],
        out["top_predictions"],
        out["evidence_groups"],
    )


@pytest.mark.parametrize("text", UNKNOWN)
def test_no_match(text):
    classifier.load()
    assert classifier.classify(text, "CERTIFICATE")["final_detected_type"] is None


def fixture_image(style):
    with pymupdf.open() as doc:
        page = doc.new_page(width=550, height=230)
        page.insert_text((40, 60), "Certificate of Completion", fontsize=28)
        page.insert_text((40, 110), "Proudly presented to Taylor Example", fontsize=19)
        page.insert_text(
            (40, 155), "For completing the data science course", fontsize=17
        )
        pix = page.get_pixmap()
        image = Image.open(BytesIO(pix.tobytes("png"))).convert("RGB")
        if style == "screenshot":
            image = image.resize((385, 161))
        if style == "decorated":
            image = Image.blend(image, Image.new("RGB", image.size, "#78a8cf"), 0.32)
            ImageDraw.Draw(image).rectangle(
                (5, 5, 544, 224), outline="goldenrod", width=6
            )
            image = image.rotate(2, fillcolor="white")
        if style == "sideways":
            image = image.transpose(Image.Transpose.ROTATE_90)
        return image


@pytest.mark.parametrize(
    "style",
    ["png", "jpg", "jpeg", "decorated", "screenshot", "scanned", "sideways", "pdf"],
)
def test_file_formats(tmp_path, style):
    classifier.load()
    image = fixture_image(style)
    path = tmp_path / (
        "invoice."
        + (
            "pdf"
            if style in ("pdf", "scanned")
            else style
            if style in ("jpg", "jpeg")
            else "png"
        )
    )
    if style in ("pdf", "scanned"):
        with pymupdf.open() as doc:
            page = doc.new_page(width=550, height=230)
            if style == "pdf":
                page.insert_text((20, 30), EXAMPLES["award"])
            else:
                buf = BytesIO()
                image.save(buf, "PNG")
                page.insert_image(page.rect, stream=buf.getvalue())
            doc.save(path)
    else:
        image.save(path)
    extracted = extract_text_from_file(path)
    assert extracted.extraction_status == "completed"
    text = extracted.classification_text()
    out = classifier.classify(
        text,
        "CERTIFICATE",
        ocr=extracted.ocr,
        quality=extracted.classification_quality(),
    )
    assert out["match_status"] == "MATCH", (
        out["decision_source"],
        out["top_predictions"],
        out["evidence_groups"],
    )


def test_bad_ocr_and_unrestricted():
    classifier.load()
    text = EXAMPLES["training"]
    bad = classifier.classify(text, "CERTIFICATE", ocr=True, quality="LOW_QUALITY")
    assert (
        bad["match_status"] == "UNCERTAIN"
        and bad["decision_source"] == "LOW_QUALITY_OCR"
    )
    good = classifier.classify(text, "ANY_TYPE")
    assert (
        good["match_status"] == "NOT_APPLICABLE"
        and good["final_detected_type"] == "CERTIFICATE"
    )
    assert bad["probabilities"] == good["probabilities"]


def test_unreadable_bitmap(tmp_path):
    path = tmp_path / "certificate.png"
    image = Image.new("RGB", (300, 160), "white")
    ImageDraw.Draw(image).ellipse((120, 50, 160, 90), fill="gray")
    image.save(path)
    result = extract_text_from_file(path)
    classifier.load()
    assert (
        classifier.classify(result.classification_text(), "CERTIFICATE", ocr=True)[
            "final_detected_type"
        ]
        is None
    )


def test_ocr_preserves_primary_input(monkeypatch, tmp_path):
    from app.services import extraction_service as service

    path = tmp_path / "scan.png"
    fixture_image("png").save(path)
    readings = iter(
        [
            ([[None, "fused" * 12, 0.8]], None),
            ([[None, EXAMPLES["training"], 0.99]], None),
        ]
    )
    monkeypatch.setattr(service, "_get_ocr_engine", lambda: lambda _: next(readings))
    result = extract_text_from_file(path)
    assert result.classification_text() == EXAMPLES["training"]
    assert "fused" * 12 in result.pages[0]["text"]

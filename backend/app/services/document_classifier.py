import json
import logging
import re
from threading import Lock
from typing import Literal, get_args

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from app.core.config import PROJECT_ROOT, settings
from app.services.document_evidence import analyze, recover_spacing, supported

Category = Literal[
    "RESUME",
    "MARKSHEET",
    "CERTIFICATE",
    "OFFER_LETTER",
    "COVER_LETTER",
    "INVOICE",
    "POLICY",
    "OTHER",
]
ExpectedType = Category | Literal["ANY_TYPE"]
POLICY_VERSION = "hybrid-v3"
CERTIFICATE_POLICY = {"high": 0.60, "moderate": 0.35, "margin": 0.15}
VERSION = "document-classifier-v1"
logger = logging.getLogger(__name__)


def trusted(name):
    root = (PROJECT_ROOT / "ml").resolve()
    path = (root / name).resolve(strict=True)
    if not path.is_relative_to(root):
        raise ValueError("Invalid model directory")
    return path


class Classifier:
    def __init__(self):
        self.model = None
        self._lock = Lock()

    def load(self) -> None:
        with self._lock:
            self._load_once()

    def _load_once(self) -> None:
        if self.model is not None or not settings.document_classifier_enabled:
            return
        try:
            labels = json.loads(
                trusted(settings.document_classifier_labels_path).read_text()
            )
            pipeline = joblib.load(trusted(settings.document_classifier_model_path))
            if (
                not isinstance(pipeline, Pipeline)
                or len(pipeline.steps) != 2
                or not isinstance(pipeline[0], TfidfVectorizer)
                or not isinstance(pipeline[1], LogisticRegression)
                or labels != {str(i): c for i, c in enumerate(get_args(Category))}
                or set(map(str, pipeline.classes_)) != set(labels)
            ):
                raise ValueError("Incompatible classifier")
            self.labels = labels
            self.model = pipeline
        except Exception as exc:  # noqa: BLE001 - isolate engine failures and suppress raw inputs
            logger.error("Document classifier unavailable (%s)", type(exc).__name__)

    def classify(self, text, expected=None, *, pages=1, ocr=False, quality=None):
        """Identify content first. Requirement information enters only in match()."""
        result = self.identify(recover_spacing(text) if ocr else text, pages, ocr)
        result["diagnostics"]["ocr_status"] = (
            "OCR_NOT_REQUIRED"
            if not ocr
            else "OCR_LOW_QUALITY"
            if quality == "LOW_QUALITY"
            else "OCR_COMPLETED"
        )
        if ocr and quality == "LOW_QUALITY" and text.strip():
            result.update(final_detected_type=None, decision_source="LOW_QUALITY_OCR")
        return match(result, expected)

    def identify(self, text, pages, ocr):
        normalized = " ".join(text.split())
        tokens = re.findall(r"\b\w\w+\b", normalized.lower())
        diagnostics = {
            "pages": pages,
            "characters": len(text),
            "words": len(normalized.split()),
            "ocr": ocr,
            "vocabulary_coverage": None,
        }
        result = {
            "model": "TFIDF_LOGISTIC_REGRESSION",
            "model_version": VERSION,
            "policy_version": POLICY_VERSION,
            "policy_settings": policy_settings(),
            "predicted_type": None,
            "confidence": None,
            "ml_predicted_type": None,
            "ml_confidence": None,
            "prediction_margin": None,
            "top_predictions": [],
            "probabilities": {},
            "structural_evidence": [],
            "evidence_groups": {},
            "evidence_strength": "NONE",
            "diagnostics": diagnostics,
            "final_detected_type": None,
            "decision_source": "UNAVAILABLE",
        }
        if self.model is None:
            return result
        try:
            vocab = self.model[0].vocabulary_
            known = [t for t in tokens if t in vocab]
            diagnostics["vocabulary_coverage"] = len(known) / max(len(tokens), 1)
            groups, sections = analyze(text)
            result.update(evidence_groups=groups, section_names=sections)
            diagnostics["sections"] = sections
            strong = supported(
                groups, settings.classification_groups, settings.category_groups
            )
            if (
                (len(set(known)) < 4 and not strong)
                or len(set(tokens)) < 3
                or len(normalized) < 12
                or normalized.count("\ufffd") > len(normalized) * 0.05
            ):
                result["decision_source"] = "INSUFFICIENT_TEXT"
                return result
            probabilities = {
                self.labels[str(k)]: float(v)
                for k, v in zip(
                    self.model.classes_,
                    self.model.predict_proba([normalized])[0],
                    strict=True,
                )
            }
            top = [
                {"type": k, "score": v}
                for k, v in sorted(probabilities.items(), key=lambda pair: -pair[1])[:3]
            ]
            label, score = top[0]["type"], top[0]["score"]
            margin = score - top[1]["score"]
            result.update(
                predicted_type=label,
                confidence=score,
                ml_predicted_type=label,
                ml_confidence=score,
                prediction_margin=margin,
                top_predictions=top,
                probabilities=probabilities,
                structural_evidence=groups.get(label, []),
                evidence_groups=groups,
                evidence_strength="STRONG"
                if label in strong
                else "LIMITED"
                if label in groups
                else "NONE",
            )
            detected, source = classify_evidence(
                label, score, margin, groups, strong, top[1]["type"]
            )
            result.update(final_detected_type=detected, decision_source=source)
            if detected and detected != label:
                result.update(
                    structural_evidence=groups[detected], evidence_strength="STRONG"
                )
            elif not detected:
                result["structural_evidence"] = sorted(
                    {key for values in groups.values() for key in values}
                )
        except Exception as exc:  # noqa: BLE001 - avoid exposing input
            logger.warning("Classification failed (%s)", type(exc).__name__)
        return result


def classify_evidence(label, score, margin, groups, strong, runner_up):
    """Resolve independent category evidence before consulting the request."""
    cert = set(groups.get("CERTIFICATE", ()))
    competing = set(strong) - {"CERTIFICATE"}
    distinctive = {"TITLE", "AWARD"} <= cert and bool(
        cert & {"RECIPIENT", "ISSUER", "ACHIEVEMENT", "CREDENTIAL"}
    )
    # A resume may list a course title. A full competing document is ambiguous.
    if competing and (label not in competing or len(competing) > 1 or distinctive):
        return None, "CONFLICTING_EVIDENCE"
    if "CERTIFICATE" in strong and not competing:
        if (
            label == "CERTIFICATE"
            and score >= CERTIFICATE_POLICY["moderate"]
            and margin >= CERTIFICATE_POLICY["margin"]
        ):
            return label, "ML_AND_STRUCTURE"
        if distinctive and (
            label == "CERTIFICATE"
            or (label == "OTHER" and score < 0.60)
            or score < 0.35
        ):
            return "CERTIFICATE", "CERTIFICATE_STRUCTURE"
        if label != "CERTIFICATE":
            return None, "CONFLICTING_EVIDENCE"
    if label == "CERTIFICATE":
        if (
            score >= CERTIFICATE_POLICY["high"]
            and cert & {"AWARD", "TITLE", "CREDENTIAL"}
            and not competing
        ):
            return label, "ML"
        return None, "INSUFFICIENT_EVIDENCE"
    if margin < settings.classification_margin:
        # Several corroborating sections can distinguish a structured document
        # from the model's broad catch-all category, even on a short page.
        if (
            runner_up == "OTHER"
            and label in strong
            and len(groups[label]) >= 5
            and margin >= 0.06
        ):
            return label, "ML_AND_STRUCTURE"
        return None, "CLOSE_PREDICTIONS"
    if label in strong:
        return label, "ML_AND_STRUCTURE"
    if score >= settings.document_classifier_confidence_threshold and (
        label != "OTHER" or not groups
    ):
        return label, "ML"
    return None, "INSUFFICIENT_EVIDENCE"


def policy_settings():
    return {
        "certificate": CERTIFICATE_POLICY,
        "confidence": settings.document_classifier_confidence_threshold,
        "margin": settings.classification_margin,
        "groups": settings.classification_groups,
        "category_groups": settings.category_groups,
    }


def current(result):
    return (
        result.get("policy_version") == POLICY_VERSION
        and result.get("model_version") == VERSION
        and result.get("policy_settings") == policy_settings()
        and result.get("decision_source") not in ("UNAVAILABLE", "REFRESH_REQUIRED")
    )


def match(result, expected):
    detected = result.get("final_detected_type")
    if expected == "ANY_TYPE":
        status = "NOT_APPLICABLE"
    elif result["decision_source"] == "UNAVAILABLE":
        status = "UNAVAILABLE"
    elif not expected:
        status = "NOT_APPLICABLE"
    elif not detected:
        status = "UNCERTAIN"
    else:
        status = "MATCH" if detected == expected else "MISMATCH"
    return {**result, "expected_type": expected, "match_status": status}


classifier = Classifier()

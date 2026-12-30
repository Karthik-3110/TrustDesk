import json
import logging
import re
from typing import Literal, get_args

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from app.core.config import PROJECT_ROOT, settings
from app.services.document_evidence import analyze, supported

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
POLICY_VERSION = "hybrid-v2"
VERSION = "document-classifier-v1"
logger = logging.getLogger(__name__)


def trusted(name):
    root = (PROJECT_ROOT / "ml").resolve()
    path = (root / name).resolve(strict=True)
    if not path.is_relative_to(root):
        raise ValueError("Invalid model directory")
    return path


class Classifier:
    model = None

    def load(self):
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
        result = self.identify(text, pages, ocr)
        if ocr and quality == "LOW_QUALITY" and result["ml_predicted_type"]:
            result.update(final_detected_type=None, decision_source="LOW_QUALITY_OCR")
        return match(result, expected)

    def identify(self, text, pages, ocr):
        normalized = " ".join(text.split())
        tokens = re.findall(r"\b\w\w+\b", normalized.lower())
        diagnostics = {
            "pages": pages,
            "characters": len(text),
            "words": len(tokens),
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
            if (
                len(set(known)) < 4
                or len(normalized) < 25
                or normalized.count("\ufffd") > len(normalized) * 0.05
            ):
                result["decision_source"] = "INSUFFICIENT_TEXT"
                return result
            groups, sections = analyze(text)
            result["section_names"] = sections
            diagnostics["sections"] = sections
            strong = supported(
                groups, settings.classification_groups, settings.category_groups
            )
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
            if any(kind != label for kind in strong):
                source = "CONFLICTING_EVIDENCE"
            elif margin < settings.classification_margin:
                source = "CLOSE_PREDICTIONS"
            elif label in strong or (
                score >= settings.document_classifier_confidence_threshold
                and (label != "OTHER" or not groups)
            ):
                result["final_detected_type"] = label
                source = "ML_AND_STRUCTURE" if label in strong else "ML"
            else:
                source = "INSUFFICIENT_EVIDENCE"
            result["decision_source"] = source
        except Exception as exc:  # noqa: BLE001 - avoid exposing input
            logger.warning("Classification failed (%s)", type(exc).__name__)
        return result


def policy_settings():
    return {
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

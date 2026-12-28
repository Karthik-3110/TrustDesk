import logging
import re
import threading
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib

from app.core.config import settings

logger = logging.getLogger("trustdesk.sentinel")


class SentinelModelError(RuntimeError):
    """Raised when the Sentinel ML model is missing, corrupted, or unusable."""


@dataclass(frozen=True)
class SentinelPrediction:
    predicted_label: str
    safe_probability: float
    suspicious_probability: float
    risk_level: str
    model_version: str


class SentinelService:
    """Loads and serves the trained Sentinel TF-IDF + LogisticRegression pipeline."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._model: Any = None
        self._load_error: str | None = None
        self._model_path: Path = settings.sentinel_model_path

    @property
    def is_loaded(self) -> bool:
        return self._model is not None and self._load_error is None

    @property
    def load_error(self) -> str | None:
        return self._load_error

    def load_model(self, model_path: Path | None = None) -> None:
        """Load the joblib model pipeline once during application startup."""
        target_path = (model_path or settings.sentinel_model_path).resolve()
        with self._lock:
            if self.is_loaded and self._model_path == target_path:
                return
            self._model_path = target_path
            self._model = None
            self._load_error = None

            if not target_path.is_file():
                self._load_error = f"Sentinel model file not found at {target_path.name}."
                logger.error("Sentinel model file not found: %s", target_path)
                return

            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    loaded = joblib.load(target_path)

                if not hasattr(loaded, "predict_proba"):
                    raise ValueError("Loaded model does not implement predict_proba().")

                classes = list(getattr(loaded, "classes_", []))
                if 0 not in classes or 1 not in classes:
                    raise ValueError(
                        f"Unexpected model classes {classes}; expected binary [0, 1]."
                    )

                self._model = loaded
                logger.info(
                    "Sentinel model '%s' loaded successfully from %s.",
                    settings.sentinel_model_version,
                    target_path.name,
                )
            except Exception as exc:
                self._model = None
                self._load_error = f"Failed to load Sentinel model: {type(exc).__name__}."
                logger.exception("Sentinel model loading failed.")

    @staticmethod
    def preprocess_text(text: str) -> str:
        """Normalize whitespace while preserving token structure for TfidfVectorizer."""
        if not text:
            return ""
        cleaned = re.sub(r"\s+", " ", text).strip()
        return cleaned

    def predict_text(self, text: str) -> SentinelPrediction:
        """Classify a single text segment using actual model probabilities."""
        if not self.is_loaded:
            raise SentinelModelError(
                self._load_error or "Sentinel model is not loaded."
            )

        cleaned = self.preprocess_text(text)
        if not cleaned:
            return SentinelPrediction(
                predicted_label="Requires Review",
                safe_probability=0.0,
                suspicious_probability=0.0,
                risk_level="REVIEW",
                model_version=settings.sentinel_model_version,
            )

        try:
            classes = list(self._model.classes_)
            idx_safe = classes.index(0)
            idx_suspicious = classes.index(1)
            probs = self._model.predict_proba([cleaned])[0]
            safe_prob = round(float(probs[idx_safe]), 4)
            suspicious_prob = round(float(probs[idx_suspicious]), 4)
        except Exception as exc:
            logger.exception("Sentinel prediction failed.")
            raise SentinelModelError(
                f"Sentinel inference failed: {type(exc).__name__}."
            ) from exc

        if suspicious_prob >= settings.sentinel_threshold:
            predicted_label = "Suspicious"
            risk_level = "HIGH"
        elif suspicious_prob >= settings.sentinel_review_threshold:
            predicted_label = "Requires Review"
            risk_level = "REVIEW"
        else:
            predicted_label = "Safe"
            risk_level = "LOW"

        return SentinelPrediction(
            predicted_label=predicted_label,
            safe_probability=safe_prob,
            suspicious_probability=suspicious_prob,
            risk_level=risk_level,
            model_version=settings.sentinel_model_version,
        )

    def scan_chunks(self, chunks: list[dict[str, Any]]) -> dict[str, Any]:
        """
        Classify each extracted chunk and aggregate document-level risk.
        Uses highest-risk chunks rather than blindly averaging probabilities.
        """
        if not chunks:
            return {
                "scan_status": "requires_review",
                "risk_level": "REVIEW",
                "safe_probability": None,
                "suspicious_probability": None,
                "model_version": settings.sentinel_model_version,
                "screening_summary": "No readable text could be extracted; manual review required.",
                "suspicious_chunks": [],
            }

        if not self.is_loaded:
            raise SentinelModelError(
                self._load_error or "Sentinel model is not loaded."
            )

        chunk_results: list[dict[str, Any]] = []
        highest_suspicious_prob = -1.0
        corresponding_safe_prob = 0.0
        suspicious_chunks: list[dict[str, Any]] = []
        review_chunks: list[dict[str, Any]] = []

        for chunk in chunks:
            pred = self.predict_text(chunk["text"])
            item = {
                "chunk_index": chunk["chunk_index"],
                "page": chunk.get("page"),
                "char_count": len(chunk["text"]),
                "predicted_label": pred.predicted_label,
                "safe_probability": pred.safe_probability,
                "suspicious_probability": pred.suspicious_probability,
                "risk_level": pred.risk_level,
            }
            chunk_results.append(item)

            if pred.suspicious_probability > highest_suspicious_prob:
                highest_suspicious_prob = pred.suspicious_probability
                corresponding_safe_prob = pred.safe_probability

            if pred.risk_level == "HIGH":
                suspicious_chunks.append(item)
            elif pred.risk_level == "REVIEW":
                review_chunks.append(item)

        if suspicious_chunks:
            scan_status = "suspicious"
            risk_level = "HIGH"
            summary = (
                f"Flagged {len(suspicious_chunks)} of {len(chunk_results)} chunk(s) "
                f"as suspicious (peak suspicious probability {highest_suspicious_prob:.2f})."
            )
            flagged_refs = suspicious_chunks[:10]
        elif review_chunks:
            scan_status = "requires_review"
            risk_level = "REVIEW"
            summary = (
                f"{len(review_chunks)} of {len(chunk_results)} chunk(s) fell in the "
                f"review band (peak suspicious probability {highest_suspicious_prob:.2f})."
            )
            flagged_refs = review_chunks[:10]
        else:
            scan_status = "safe"
            risk_level = "LOW"
            summary = (
                f"Scanned {len(chunk_results)} chunk(s); no suspicious patterns flagged "
                f"(peak suspicious probability {highest_suspicious_prob:.2f})."
            )
            flagged_refs = []

        return {
            "scan_status": scan_status,
            "risk_level": risk_level,
            "safe_probability": corresponding_safe_prob,
            "suspicious_probability": highest_suspicious_prob,
            "model_version": settings.sentinel_model_version,
            "screening_summary": summary,
            "suspicious_chunks": flagged_refs,
        }


sentinel_service = SentinelService()

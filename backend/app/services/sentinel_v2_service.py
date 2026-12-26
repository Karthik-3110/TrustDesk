import logging
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.config import settings

logger = logging.getLogger("trustdesk.sentinel.v2")

REQUIRED_MODEL_FILES = ("config.json", "model.safetensors", "tokenizer.json")


class SentinelV2ModelError(RuntimeError):
    """Raised when Sentinel V2 (DistilBERT) is missing, corrupted, or fails inference."""


@dataclass(frozen=True)
class SentinelV2Prediction:
    predicted_class: int  # 0 = SAFE, 1 = SUSPICIOUS
    predicted_label: str  # "Safe" | "Requires Review" | "Suspicious"
    safe_probability: float
    suspicious_probability: float
    risk_level: str  # "LOW" | "REVIEW" | "HIGH"
    model_version: str
    token_count: int
    truncated: bool


class SentinelV2Service:
    """
    Loads and serves the fine-tuned Sentinel V2 DistilBERT binary classifier.
    Label mapping: 0 = SAFE, 1 = SUSPICIOUS.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tokenizer: Any = None
        self._model: Any = None
        self._device: Any = None
        self._torch: Any = None
        self._load_error: str | None = None
        self._model_dir: Path = settings.sentinel_v2_model_dir

    @property
    def is_loaded(self) -> bool:
        return (
            self._model is not None
            and self._tokenizer is not None
            and self._load_error is None
        )

    @property
    def load_error(self) -> str | None:
        return self._load_error

    @property
    def device_name(self) -> str:
        return str(self._device) if self._device is not None else "unloaded"

    def load_model(self, model_dir: Path | None = None) -> None:
        """Load the DistilBERT model and tokenizer once during FastAPI startup."""
        target_dir = (model_dir or settings.sentinel_v2_model_dir).resolve()
        with self._lock:
            self._model_dir = target_dir
            self._model = None
            self._tokenizer = None
            self._device = None
            self._load_error = None

            if not target_dir.is_dir():
                self._load_error = "Sentinel V2 model directory is missing."
                logger.error("Sentinel V2 model directory not found: %s", target_dir)
                return

            missing_files = [
                fname for fname in REQUIRED_MODEL_FILES if not (target_dir / fname).is_file()
            ]
            if missing_files:
                self._load_error = (
                    f"Sentinel V2 model directory is incomplete (missing: {', '.join(missing_files)})."
                )
                logger.error(
                    "Sentinel V2 missing required files %s in %s",
                    missing_files,
                    target_dir,
                )
                return

            try:
                import torch
                from transformers import AutoModelForSequenceClassification, AutoTokenizer

                device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

                tokenizer = AutoTokenizer.from_pretrained(
                    str(target_dir),
                    local_files_only=True,
                )
                model = AutoModelForSequenceClassification.from_pretrained(
                    str(target_dir),
                    local_files_only=True,
                )

                num_labels = getattr(model.config, "num_labels", None)
                if num_labels != 2:
                    raise ValueError(
                        f"Expected binary classifier (num_labels=2), got {num_labels}."
                    )

                model.to(device)
                model.eval()

                self._torch = torch
                self._device = device
                self._tokenizer = tokenizer
                self._model = model

                logger.info(
                    "Sentinel V2 model '%s' loaded successfully on %s.",
                    settings.sentinel_v2_model_version,
                    device,
                )
            except Exception as exc:
                self._model = None
                self._tokenizer = None
                self._device = None
                self._load_error = f"Failed to load Sentinel V2 model: {type(exc).__name__}."
                logger.exception("Sentinel V2 model loading failed.")

    @staticmethod
    def preprocess_text(text: str) -> str:
        """Normalize whitespace without altering words or case semantics."""
        if not text:
            return ""
        return re.sub(r"\s+", " ", text).strip()

    def predict_text(self, text: str) -> SentinelV2Prediction:
        """Run DistilBERT inference on a single text chunk under torch.no_grad()."""
        if not self.is_loaded or self._torch is None:
            raise SentinelV2ModelError(
                self._load_error or "Sentinel V2 model is not loaded."
            )

        cleaned = self.preprocess_text(text)
        if not cleaned:
            return SentinelV2Prediction(
                predicted_class=0,
                predicted_label="Requires Review",
                safe_probability=0.0,
                suspicious_probability=0.0,
                risk_level="REVIEW",
                model_version=settings.sentinel_v2_model_version,
                token_count=0,
                truncated=False,
            )

        max_len = settings.sentinel_v2_max_length
        try:
            # Measure true token length before truncation so truncation is never silent.
            raw_ids = self._tokenizer(
                cleaned,
                add_special_tokens=True,
                truncation=False,
                padding=False,
            )["input_ids"]
            raw_token_count = len(raw_ids)
            was_truncated = raw_token_count > max_len

            inputs = self._tokenizer(
                cleaned,
                truncation=True,
                max_length=max_len,
                padding=True,
                return_tensors="pt",
            )
            inputs = {k: v.to(self._device) for k, v in inputs.items()}

            with self._torch.no_grad():
                outputs = self._model(**inputs)
                probs = self._torch.softmax(outputs.logits, dim=-1)[0]

            # Explicit label mapping: 0 = SAFE, 1 = SUSPICIOUS
            safe_prob = round(float(probs[0].item()), 4)
            suspicious_prob = round(float(probs[1].item()), 4)
            predicted_class = 1 if suspicious_prob >= settings.sentinel_v2_threshold else 0
        except Exception as exc:
            logger.exception("Sentinel V2 inference failed.")
            raise SentinelV2ModelError(
                f"Sentinel V2 inference failed: {type(exc).__name__}."
            ) from exc

        if suspicious_prob >= settings.sentinel_v2_threshold:
            predicted_label = "Suspicious"
            risk_level = "HIGH"
        elif suspicious_prob >= settings.sentinel_v2_review_threshold:
            predicted_label = "Requires Review"
            risk_level = "REVIEW"
        else:
            predicted_label = "Safe"
            risk_level = "LOW"

        if was_truncated:
            logger.warning(
                "Sentinel V2 chunk truncated from %d to %d tokens.",
                raw_token_count,
                max_len,
            )

        return SentinelV2Prediction(
            predicted_class=predicted_class,
            predicted_label=predicted_label,
            safe_probability=safe_prob,
            suspicious_probability=suspicious_prob,
            risk_level=risk_level,
            model_version=settings.sentinel_v2_model_version,
            token_count=raw_token_count,
            truncated=was_truncated,
        )

    def scan_chunks(self, chunks: list[dict[str, Any]]) -> dict[str, Any]:
        """
        Classify every chunk using Sentinel V2 and aggregate document-level risk.
        Uses conservative peak-risk aggregation so a single high-risk chunk cannot
        be hidden by averaging with safe chunks.
        """
        if not chunks:
            return {
                "scan_status": "requires_review",
                "risk_level": "REVIEW",
                "safe_probability": None,
                "suspicious_probability": None,
                "model_version": settings.sentinel_v2_model_version,
                "screening_summary": "No readable text could be extracted; manual review required.",
                "suspicious_chunks": [],
            }

        if not self.is_loaded:
            raise SentinelV2ModelError(
                self._load_error or "Sentinel V2 model is not loaded."
            )

        chunk_results: list[dict[str, Any]] = []
        highest_suspicious_prob = -1.0
        corresponding_safe_prob = 0.0
        suspicious_chunks: list[dict[str, Any]] = []
        review_chunks: list[dict[str, Any]] = []
        truncated_count = 0

        for chunk in chunks:
            pred = self.predict_text(chunk["text"])
            if pred.truncated:
                truncated_count += 1

            item = {
                "chunk_index": chunk["chunk_index"],
                "page": chunk.get("page"),
                "char_count": len(chunk["text"]),
                "token_count": pred.token_count,
                "truncated": pred.truncated,
                "predicted_class": pred.predicted_class,
                "predicted_label": pred.predicted_label,
                "safe_probability": pred.safe_probability,
                "suspicious_probability": pred.suspicious_probability,
                "risk_level": pred.risk_level,
                "text_excerpt": self.preprocess_text(chunk["text"])[:320],
            }
            chunk_results.append(item)

            if pred.suspicious_probability > highest_suspicious_prob:
                highest_suspicious_prob = pred.suspicious_probability
                corresponding_safe_prob = pred.safe_probability

            if pred.risk_level == "HIGH":
                suspicious_chunks.append(item)
            elif pred.risk_level == "REVIEW":
                review_chunks.append(item)

        trunc_note = (
            f" ({truncated_count} chunk(s) truncated at {settings.sentinel_v2_max_length} tokens.)"
            if truncated_count > 0
            else ""
        )

        if suspicious_chunks:
            scan_status = "suspicious"
            risk_level = "HIGH"
            summary = (
                f"Flagged {len(suspicious_chunks)} of {len(chunk_results)} chunk(s) "
                f"as suspicious (peak suspicious probability {highest_suspicious_prob:.2f})."
                f"{trunc_note}"
            )
            flagged_refs = suspicious_chunks[:10]
        elif review_chunks:
            scan_status = "requires_review"
            risk_level = "REVIEW"
            summary = (
                f"{len(review_chunks)} of {len(chunk_results)} chunk(s) fell in the "
                f"review band (peak suspicious probability {highest_suspicious_prob:.2f})."
                f"{trunc_note}"
            )
            flagged_refs = review_chunks[:10]
        else:
            scan_status = "safe"
            risk_level = "LOW"
            summary = (
                f"Scanned {len(chunk_results)} chunk(s); no suspicious patterns flagged "
                f"(peak suspicious probability {highest_suspicious_prob:.2f})."
                f"{trunc_note}"
            )
            flagged_refs = []

        return {
            "scan_status": scan_status,
            "risk_level": risk_level,
            "safe_probability": corresponding_safe_prob,
            "suspicious_probability": highest_suspicious_prob,
            "model_version": settings.sentinel_v2_model_version,
            "screening_summary": summary,
            "suspicious_chunks": flagged_refs,
        }


sentinel_v2_service = SentinelV2Service()

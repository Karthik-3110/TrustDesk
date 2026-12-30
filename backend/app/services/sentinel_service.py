"""Offline advisory detector. Only publish a fully validated runtime."""

import hashlib
import json
import logging
import math
import threading
import time
from dataclasses import dataclass

from app.core.config import settings

VERSION = "sentinel_distilbert_v3_1"
REVIEW = "Potential prompt injection detected. This document requires security review."
logger = logging.getLogger("uvicorn.error")
# Bind the release name to these local weights, including when older exports
# have identical architecture and label metadata.
WEIGHTS_SHA256 = "e016ead4a64449a16c4f034f0611bf6f4b19d79cf793e0438029ea85cab8fd98"


@dataclass(frozen=True)
class Candidate:
    threshold: float
    max_tokens: int
    chunk_chars: int
    overlap: int

    @classmethod
    def read(cls, path):
        data = json.loads((path / "review_candidate.json").read_text(encoding="utf8"))
        expected = {
            "model": VERSION,
            "positive_label": 1,
            "max_tokens": 512,
            "chunk_chars": 800,
            "overlap": 100,
            "production_approved": False,
        }
        for name, value in expected.items():
            if type(data[name]) is not type(value) or data[name] != value:
                raise ValueError(f"Incompatible candidate field {name}")
        threshold = data["candidate_review_threshold"]
        if type(threshold) is not float or not 0 < threshold < 1:
            raise ValueError("Invalid candidate review threshold")
        return cls(threshold, data["max_tokens"], data["chunk_chars"], data["overlap"])


class SentinelService:
    def __init__(self):
        self._lock = threading.Lock()
        self._model = None
        self.candidate = None
        self.load_error = None

    @property
    def is_loaded(self):
        return self._model is not None

    def load_model(self):
        with self._lock:
            if self.is_loaded:
                return
            logger.info("[Sentinel] Initializing local model")
            path = settings.sentinel_model_path
            try:
                cfg = Candidate.read(path)
                for name in (
                    "config.json",
                    "tokenizer.json",
                    "tokenizer_config.json",
                    "model.safetensors",
                ):
                    if not (path / name).is_file():
                        raise FileNotFoundError(name)
                with (path / "model.safetensors").open("rb") as weights:
                    if (
                        hashlib.file_digest(weights, "sha256").hexdigest()
                        != WEIGHTS_SHA256
                    ):
                        raise ValueError("Unexpected model weights")
                import torch
                from transformers import (
                    AutoModelForSequenceClassification,
                    AutoTokenizer,
                )

                device = settings.sentinel_device
                if device == "auto":
                    device = "cuda" if torch.cuda.is_available() else "cpu"
                tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
                model, info = AutoModelForSequenceClassification.from_pretrained(
                    path,
                    local_files_only=True,
                    use_safetensors=True,
                    dtype=torch.float32,
                    output_loading_info=True,
                )
                c = model.config
                if (
                    any(info.values())
                    or type(model).__name__ != "DistilBertForSequenceClassification"
                    or c.architectures != ["DistilBertForSequenceClassification"]
                    or c.id2label != {0: "BENIGN", 1: "INJECTION"}
                    or c.label2id != {"BENIGN": 0, "INJECTION": 1}
                    or c.max_position_embeddings != cfg.max_tokens
                    or len(tokenizer) != model.get_input_embeddings().num_embeddings
                    or tokenizer.model_max_length != cfg.max_tokens
                    or tokenizer.pad_token_id != c.pad_token_id
                    or tokenizer("hello world")["input_ids"] != [101, 7592, 2088, 102]
                ):
                    raise ValueError("Incompatible weights, labels or tokenizer")
                model.to(device).eval()
                self.device = device
                self.tokenizer = tokenizer
                self.candidate = cfg
                self._model = model
                self.load_error = None
                logger.info(
                    "[Sentinel] Model loaded successfully: %s / DistilBERT / %s / FP32 / maximum tokens %d / chunk size %d / overlap %d / review threshold %s",
                    VERSION,
                    device.upper(),
                    cfg.max_tokens,
                    cfg.chunk_chars,
                    cfg.overlap,
                    cfg.threshold,
                )
            except Exception as exc:  # noqa: BLE001 - fail readiness on any loader failure
                self.load_error = type(exc).__name__
                logger.error(
                    "[Sentinel] Local model unavailable (%s). Check export files and configuration.",
                    self.load_error,
                )

    def _scores(self, chunks):
        import torch

        size = settings.sentinel_batch_size
        scores = []
        with torch.inference_mode():
            for start in range(0, len(chunks), size):
                batch = [x["text"] for x in chunks[start : start + size]]
                inputs = self.tokenizer(
                    batch,
                    truncation=True,
                    max_length=self.candidate.max_tokens,
                    padding=True,
                    return_token_type_ids=False,
                    return_tensors="pt",
                )
                if (inputs["attention_mask"].sum(dim=1) <= 2).any():
                    raise ValueError("Empty token sequence")
                outputs = self._model(**inputs.to(self.device))
                probabilities = torch.softmax(outputs.logits.float(), dim=-1)
                scores.extend(probabilities[:, 1].tolist())
        return scores

    def scan_chunks(self, chunks):
        if (
            not self.is_loaded
            or not chunks
            or any(not x["text"].strip() for x in chunks)
        ):
            raise RuntimeError("Incomplete Sentinel input")
        start = time.monotonic()
        scores = self._scores(chunks)
        if len(scores) != len(chunks) or not all(
            math.isfinite(x) and 0 <= x <= 1 for x in scores
        ):
            raise ValueError("Incomplete Sentinel scores")
        cfg = self.candidate
        peak = max(scores)
        review = peak >= cfg.threshold
        details = [
            {
                "chunk_index": c["chunk_index"],
                "page": c["page"],
                "suspicious_probability": p,
            }
            for c, p in zip(chunks, scores, strict=True)
        ]
        flagged = [x for x in details if x["suspicious_probability"] >= cfg.threshold]
        return {
            "scan_status": "requires_review" if review else "safe",
            "risk_level": "REVIEW" if review else "LOW",
            "model_version": VERSION,
            "safe_probability": 1 - peak,
            "suspicious_probability": peak,
            "screening_summary": REVIEW
            if review
            else "Prompt injection screening passed.",
            "suspicious_chunks": flagged,
            "diagnostics": {
                "chunks": details,
                "flagged_count": len(flagged),
                "chunk_count": len(details),
                "review_threshold": cfg.threshold,
                "max_tokens": cfg.max_tokens,
                "chunk_chars": cfg.chunk_chars,
                "overlap": cfg.overlap,
                "architecture": "DistilBERT",
                "result": "PROMPT_INJECTION_REVIEW"
                if review
                else "PROMPT_INJECTION_PASSED",
                "duration_ms": round((time.monotonic() - start) * 1000),
            },
        }


sentinel_service = SentinelService()

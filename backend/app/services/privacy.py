import logging
from collections import Counter

from app.core.config import settings

logger = logging.getLogger(__name__)
engine = None
VERSION = "presidio-2.2.366-en-sm-3.8-1"
SIGNIFICANT = {"BANK_ACCOUNT", "CREDIT_CARD", "IN_PAN", "IN_AADHAAR"}


def load():
    global engine
    if engine is not None or not settings.pii_detection_enabled or settings.pii_language != "en":
        return
    try:
        import en_core_web_sm  # Ensure offline availability before spaCy initialization
        from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer
        from presidio_analyzer.nlp_engine import SpacyNlpEngine

        nlp = SpacyNlpEngine(models=[{"lang_code": "en", "model_name": en_core_web_sm.__name__}])
        analyzer = AnalyzerEngine(nlp_engine=nlp, supported_languages=["en"])
        for kind, regex in (
            ("IN_PAN", r"\b[A-Z]{3}[ABCFGHLJPT][A-Z]\d{4}[A-Z]\b"),
            ("IN_AADHAAR", r"\b[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}\b"),
            (
                "BANK_ACCOUNT",
                r"\b(?:bank account|account|a/c|acct)\s*(?:no\.?|number)?\s*[:#-]?\s*\d{9,18}\b",
            ),
            ("PHONE_NUMBER", r"\b(?:91[ -]?)?[6-9]\d{4}[ -]?\d{5}\b"),
        ):
            analyzer.registry.add_recognizer(
                PatternRecognizer(supported_entity=kind, patterns=[Pattern(kind, regex, 0.72)])
            )
        engine = analyzer
    except Exception as exc:  # noqa: BLE001 - isolate engine failures and suppress raw inputs
        logger.error("Privacy engine unavailable (%s)", type(exc).__name__)


def detect(text):
    if engine is not None:
        try:
            counts = Counter()
            for pos in range(0, len(text), 20000):
                start = max(0, pos - 128)
                hits = engine.analyze(
                    text=text[start : pos + 20128],
                    language="en",
                    score_threshold=0.4,
                    entities=sorted(SIGNIFICANT | {"PERSON", "EMAIL_ADDRESS", "PHONE_NUMBER"}),
                )
                counts.update(h.entity_type for h in hits if pos <= start + h.start < pos + 20000)
            return {
                "status": "SENSITIVE"
                if SIGNIFICANT.intersection(counts)
                else ("REVIEW" if counts else "CLEAR"),
                "version": VERSION,
                "pii_detected": bool(counts),
                "total_findings": sum(counts.values()),
                "categories": [{"type": k, "count": v} for k, v in counts.items()],
            }
        except Exception as exc:  # noqa: BLE001 - isolate engine failures and suppress raw inputs
            logger.warning("Privacy check failed (%s)", type(exc).__name__)
    return {"status": "UNAVAILABLE", "version": VERSION}

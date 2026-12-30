import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent

# Load backend/.env first so backend configuration takes precedence,
# then fall back to root .env for shared variables (e.g. POSTGRES_*).
load_dotenv(BACKEND_DIR / ".env", override=False)
load_dotenv(PROJECT_ROOT / ".env", override=False)


def _parse_allowed_origins(raw_origins: str | None) -> list[str]:
    if not raw_origins:
        return ["http://localhost:5173", "http://127.0.0.1:5173"]
    origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]
    return origins or ["http://localhost:5173", "http://127.0.0.1:5173"]


class Settings:
    def __init__(self) -> None:
        self.backend_dir: Path = BACKEND_DIR
        self.project_root: Path = PROJECT_ROOT
        self.allowed_origins: list[str] = _parse_allowed_origins(
            os.getenv("ALLOWED_ORIGINS")
        )
        self.firebase_service_account_path: str | None = os.getenv(
            "FIREBASE_SERVICE_ACCOUNT_PATH"
        )
        self.firebase_service_account_json: str | None = os.getenv(
            "FIREBASE_SERVICE_ACCOUNT_JSON"
        )
        self.app_env: str = os.getenv("APP_ENV", "development").strip().lower()
        raw_setup_key = os.getenv("SUPERADMIN_SETUP_KEY")
        self.superadmin_setup_key: str | None = (
            raw_setup_key.strip() if raw_setup_key and raw_setup_key.strip() else None
        )

        self.max_upload_files = max(1, min(100, int(os.getenv("MAX_UPLOAD_FILES", "20"))))
        self.upload_concurrency = max(1, min(8, int(os.getenv("UPLOAD_CONCURRENCY", "2"))))
        # Temporary non-persistent Super Admin session limits (max 30m, idle 5m)
        self.admin_session_seconds = min(1800, max(60, int(os.getenv("ADMIN_SESSION_SECONDS", "1800"))))
        self.admin_idle_seconds = min(300, max(30, int(os.getenv("ADMIN_IDLE_SECONDS", "300"))))
        if self.app_env not in {"test", "development", "production"}:
            raise RuntimeError("Set APP_ENV to development, test or production.")
        if self.app_env != "test" and os.getenv("FIREBASE_AUTH_EMULATOR_HOST"):
            raise RuntimeError("Firebase emulator is permitted only in tests.")
        if self.app_env == "production":
            if not os.getenv("TRUSTDESK_STORAGE_ROOT"):
                raise RuntimeError("Configure a private persistent TRUSTDESK_STORAGE_ROOT.")
            if any(not origin.startswith("https://") or "*" in origin for origin in self.allowed_origins):
                raise RuntimeError("Configure explicit HTTPS origins for production.")

        self.document_classifier_enabled = os.getenv("DOCUMENT_CLASSIFIER_ENABLED", "true").lower() == "true"
        self.document_classifier_model_path = os.getenv("DOCUMENT_CLASSIFIER_MODEL_PATH", "document_classifier/A_tfidf.joblib")
        self.document_classifier_labels_path = os.getenv("DOCUMENT_CLASSIFIER_LABELS_PATH", "document_classifier/labels.json")
        self.document_classifier_confidence_threshold = float(os.getenv("DOCUMENT_CLASSIFIER_CONFIDENCE_THRESHOLD", "0.80"))
        self.classification_margin = float(os.getenv("DOCUMENT_CLASSIFIER_MIN_MARGIN", "0.12"))
        self.classification_groups = int(os.getenv("DOCUMENT_CLASSIFIER_MIN_GROUPS", "3"))
        self.category_groups = {
            label: int(os.getenv(f"DOCUMENT_CLASSIFIER_{label}_GROUPS", str(default)))
            for label, default in {
                "CERTIFICATE": 2, "INVOICE": 3, "MARKSHEET": 3,
                "RESUME": self.classification_groups, "POLICY": self.classification_groups,
                "COVER_LETTER": self.classification_groups, "OFFER_LETTER": self.classification_groups,
            }.items()
        }
        if min(self.category_groups.values()) < 2:
            raise RuntimeError("At least two independent evidence groups are required.")
        if not (0 <= self.classification_margin <= 1 and self.classification_groups >= 3 and 0 <= self.document_classifier_confidence_threshold <= 1):
            raise ValueError("Invalid document classification settings.")
        self.clamav_enabled = os.getenv("CLAMAV_ENABLED", "true").lower() == "true"
        self.clamav_host = os.getenv("CLAMAV_HOST", "127.0.0.1")
        self.clamav_port = int(os.getenv("CLAMAV_PORT", "3310"))
        self.clamav_timeout_seconds = int(os.getenv("CLAMAV_TIMEOUT_SECONDS", "60"))
        # Sentinel ML configuration
        self.sentinel_model_path = (PROJECT_ROOT / os.getenv(
            "SENTINEL_MODEL_PATH", "ml/sentinel_distilbert_v3_1"
        )).resolve()
        self.sentinel_device = os.getenv("SENTINEL_DEVICE", "auto").lower()
        self.sentinel_batch_size = int(os.getenv("SENTINEL_BATCH_SIZE", "8"))
        if self.sentinel_device not in {"auto", "cuda", "cpu"} or not 1 <= self.sentinel_batch_size <= 32:
            raise ValueError("Expected Sentinel device auto/cpu/cuda and batch size 1-32.")
        self.max_upload_bytes: int = int(
            os.getenv("MAX_UPLOAD_BYTES", str(15 * 1024 * 1024))
        )
        self.max_document_pages: int = int(
            os.getenv("MAX_DOCUMENT_PAGES", "100")
        )


settings = Settings()

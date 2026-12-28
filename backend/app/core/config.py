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
        raw_superadmin_uid = os.getenv("TRUSTDESK_SUPERADMIN_FIREBASE_UID")
        self.superadmin_firebase_uid: str | None = (
            raw_superadmin_uid.strip() if raw_superadmin_uid and raw_superadmin_uid.strip() else None
        )

        self.max_upload_files = max(1, min(100, int(os.getenv("MAX_UPLOAD_FILES", "20"))))
        self.upload_concurrency = max(1, min(8, int(os.getenv("UPLOAD_CONCURRENCY", "2"))))
        self.require_admin_mfa = os.getenv("REQUIRE_ADMIN_MFA", "false").lower() == "true"
        self.admin_session_seconds = int(os.getenv("ADMIN_SESSION_SECONDS", "3600"))
        if self.app_env not in {"test", "development", "production"}:
            raise RuntimeError("Set APP_ENV to development, test or production.")
        if self.app_env != "test" and os.getenv("FIREBASE_AUTH_EMULATOR_HOST"):
            raise RuntimeError("Firebase emulator is permitted only in tests.")
        if self.app_env == "production":
            if not os.getenv("TRUSTDESK_STORAGE_ROOT"):
                raise RuntimeError("Configure a private persistent TRUSTDESK_STORAGE_ROOT.")
            if not self.superadmin_firebase_uid:
                raise RuntimeError("Set TRUSTDESK_SUPERADMIN_FIREBASE_UID before serving production.")
            if any(not origin.startswith("https://") or "*" in origin for origin in self.allowed_origins):
                raise RuntimeError("Configure explicit HTTPS origins for production.")

        # Sentinel ML configuration
        raw_model_path = os.getenv("SENTINEL_MODEL_PATH")
        if raw_model_path and raw_model_path.strip():
            candidate = Path(raw_model_path.strip())
            self.sentinel_model_path: Path = (
                candidate if candidate.is_absolute() else (BACKEND_DIR / candidate).resolve()
            )
        else:
            self.sentinel_model_path = (
                PROJECT_ROOT / "ml" / "sentinel_english_model.pkl"
            ).resolve()

        self.sentinel_model_version: str = os.getenv(
            "SENTINEL_MODEL_VERSION", "sentinel_english_v1"
        )
        self.sentinel_threshold: float = float(
            os.getenv("SENTINEL_THRESHOLD", "0.60")
        )
        self.sentinel_review_threshold: float = float(
            os.getenv("SENTINEL_REVIEW_THRESHOLD", "0.50")
        )

        # Sentinel V2 (DistilBERT) configuration
        self.sentinel_active_version: str = (
            os.getenv("SENTINEL_ACTIVE_VERSION", "v2").strip().lower()
        )
        if self.sentinel_active_version not in {"v1","v2"}:
            raise RuntimeError("SENTINEL_ACTIVE_VERSION must be v1 or v2.")
        raw_v2_dir = os.getenv("SENTINEL_V2_MODEL_DIR")
        if raw_v2_dir and raw_v2_dir.strip():
            v2_candidate = Path(raw_v2_dir.strip())
            self.sentinel_v2_model_dir: Path = (
                v2_candidate
                if v2_candidate.is_absolute()
                else (BACKEND_DIR / v2_candidate).resolve()
            )
        else:
            self.sentinel_v2_model_dir = (
                PROJECT_ROOT / "ml" / "sentinel_v2_improved_distilbert"
            ).resolve()

        self.sentinel_v2_model_version: str = os.getenv(
            "SENTINEL_V2_MODEL_VERSION", "sentinel_distilbert_v2_1"
        )
        self.sentinel_v2_max_length: int = int(
            os.getenv("SENTINEL_V2_MAX_LENGTH", "256")
        )
        self.sentinel_v2_threshold: float = float(
            os.getenv("SENTINEL_V2_THRESHOLD", str(self.sentinel_threshold))
        )
        self.sentinel_v2_review_threshold: float = float(
            os.getenv(
                "SENTINEL_V2_REVIEW_THRESHOLD",
                str(self.sentinel_review_threshold),
            )
        )
        self.max_upload_bytes: int = int(
            os.getenv("MAX_UPLOAD_BYTES", str(15 * 1024 * 1024))
        )
        self.max_document_pages: int = int(
            os.getenv("MAX_DOCUMENT_PAGES", "100")
        )


settings = Settings()

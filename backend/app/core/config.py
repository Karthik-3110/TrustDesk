import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent

# Load backend/.env first so backend configuration takes precedence,
# then fall back to root .env for shared variables (e.g. POSTGRES_*).
load_dotenv(BACKEND_DIR / ".env", override=True)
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


settings = Settings()

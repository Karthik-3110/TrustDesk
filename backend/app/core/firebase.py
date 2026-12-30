import json
import logging
import os
from pathlib import Path
from typing import Any

import firebase_admin
from firebase_admin import auth as firebase_auth
from firebase_admin import credentials
from firebase_admin import exceptions as firebase_exceptions

from app.core.config import settings

logger = logging.getLogger("trustdesk.firebase")


class FirebaseConfigError(RuntimeError):
    """Raised when Firebase Admin SDK credentials are missing or invalid."""


class FirebaseServiceUnavailableError(RuntimeError):
    """Raised when Firebase Auth verification service is temporarily unreachable."""


def _validate_service_account_dict(info: dict[str, Any]) -> None:
    required_keys = ("type", "project_id", "private_key", "client_email")
    missing = [key for key in required_keys if not info.get(key)]
    if missing or info.get("type") != "service_account":
        raise FirebaseConfigError(
            "Firebase service-account JSON is missing required service account fields."
        )


def _resolve_credential() -> credentials.Base:
    raw_json = settings.firebase_service_account_json
    if raw_json and raw_json.strip():
        try:
            service_account_info = json.loads(raw_json)
        except json.JSONDecodeError as exc:
            logger.error("Invalid JSON in FIREBASE_SERVICE_ACCOUNT_JSON.")
            raise FirebaseConfigError(
                "Invalid FIREBASE_SERVICE_ACCOUNT_JSON configuration."
            ) from exc

        if not isinstance(service_account_info, dict):
            raise FirebaseConfigError(
                "FIREBASE_SERVICE_ACCOUNT_JSON must be a JSON object."
            )
        _validate_service_account_dict(service_account_info)
        return credentials.Certificate(service_account_info)

    raw_path = settings.firebase_service_account_path
    if raw_path and raw_path.strip():
        cred_path = Path(raw_path.strip())
        if not cred_path.is_absolute():
            cred_path = settings.backend_dir / cred_path
        cred_path = cred_path.resolve()

        if not cred_path.is_file():
            logger.error(
                "Firebase service-account file not found at resolved path: %s",
                cred_path,
            )
            raise FirebaseConfigError(
                "Firebase service-account file was not found at the configured path."
            )

        if not os.access(cred_path, os.R_OK):
            logger.error(
                "Firebase service-account file is not readable: %s",
                cred_path,
            )
            raise FirebaseConfigError(
                "Firebase service-account file is not readable."
            )

        try:
            with cred_path.open("r", encoding="utf-8") as fh:
                service_account_info = json.load(fh)
        except json.JSONDecodeError as exc:
            logger.error(
                "Firebase service-account file contains invalid JSON: %s",
                cred_path,
            )
            raise FirebaseConfigError(
                "Firebase service-account file contains invalid JSON."
            ) from exc
        except OSError as exc:
            logger.error(
                "Unable to read Firebase service-account file: %s",
                cred_path,
            )
            raise FirebaseConfigError(
                "Unable to read Firebase service-account file."
            ) from exc

        if not isinstance(service_account_info, dict):
            raise FirebaseConfigError(
                "Firebase service-account file must contain a JSON object."
            )
        _validate_service_account_dict(service_account_info)

        try:
            return credentials.Certificate(service_account_info)
        except ValueError as exc:
            logger.error("Invalid Firebase service-account certificate.")
            raise FirebaseConfigError(
                "Invalid Firebase service-account credentials."
            ) from exc

    logger.error(
        "Firebase Admin credentials are not configured in backend/.env."
    )
    raise FirebaseConfigError(
        "Firebase Admin credentials are not configured. "
        "Set FIREBASE_SERVICE_ACCOUNT_PATH in backend/.env."
    )


def get_firebase_app() -> firebase_admin.App:
    """Initialize Firebase Admin SDK once and return the default app."""
    if firebase_admin._apps:
        return firebase_admin.get_app()

    try:
        if settings.app_env == "test" and os.getenv("FIREBASE_AUTH_EMULATOR_HOST") == "127.0.0.1:19099":
            return firebase_admin.initialize_app(options={"projectId": "demo-trustdesk"})
        cred = _resolve_credential()
        app = firebase_admin.initialize_app(cred)
        logger.info("Firebase Admin SDK initialized successfully.")
        return app
    except FirebaseConfigError:
        raise
    except ValueError as exc:
        # Handle rare concurrent initialization race cleanly
        if firebase_admin._apps:
            return firebase_admin.get_app()
        logger.error("Firebase Admin SDK initialization failed.")
        raise FirebaseConfigError(
            "Failed to initialize Firebase Admin SDK."
        ) from exc


def verify_firebase_id_token(id_token: str) -> dict[str, Any]:
    """Verify a Firebase ID token and return its decoded claims."""
    app = get_firebase_app()
    try:
        return firebase_auth.verify_id_token(id_token, app=app, check_revoked=settings.app_env == "production")
    except firebase_auth.CertificateFetchError as exc:
        logger.error("Failed to fetch Firebase public certificates: %s", type(exc).__name__)
        raise FirebaseServiceUnavailableError(
            "Unable to reach Firebase verification service."
        ) from exc
    except firebase_exceptions.UnavailableError as exc:
        logger.error("Firebase verification service temporarily unavailable.")
        raise FirebaseServiceUnavailableError(
            "Firebase verification service is temporarily unavailable."
        ) from exc

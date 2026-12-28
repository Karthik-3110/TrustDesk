"""Create identities and PDFs exclusively for the local Playwright suite."""

import os
from pathlib import Path
import pymupdf
from firebase_admin import auth
from app.core.firebase import get_firebase_app

if (
    os.getenv("APP_ENV") != "test"
    or os.getenv("FIREBASE_AUTH_EMULATOR_HOST") != "127.0.0.1:19099"
    or not os.getenv("POSTGRES_DB", "").endswith("_test")
):
    raise SystemExit("Local Firebase emulator and isolated test database required.")
assert get_firebase_app().project_id == "demo-trustdesk"
for role in ("admin", "member"):
    uid = "e2e-" + role
    try:
        auth.create_user(
            uid=uid,
            email=role + "@example.test",
            email_verified=True,
            display_name="Browser " + role,
            password=os.environ["TD_TEST_PASSWORD"],
        )
    except auth.UidAlreadyExistsError:
        auth.update_user(uid, password=os.environ["TD_TEST_PASSWORD"])

folder = Path(os.environ["TD_FIXTURES"])
folder.mkdir(exist_ok=True)
for name in ("policy", "internal", "cancel"):
    with pymupdf.open() as file:
        file.new_page().insert_text(
            (40, 50), "Annual leave policy for staff. Employees receive twenty days of annual leave."
        )
        (folder / (name + ".pdf")).write_bytes(file.tobytes())

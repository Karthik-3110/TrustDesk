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
for role in ("admin", "member", "reviewer"):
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
            (40, 50),
            "Annual leave policy for staff. Employees receive twenty days of annual leave.",
        )
        (folder / (name + ".pdf")).write_bytes(file.tobytes())

# Isolated organization for the three-account request exchange browser test.
from app.db.database import SessionLocal
from app.db.models import Membership, Tenant, User

with SessionLocal.begin() as db:
    owner = db.query(User).filter_by(firebase_uid="e2e-admin").first()
    if not owner:
        owner = User(
            firebase_uid="e2e-admin",
            email="admin@example.test",
            full_name="Browser admin",
            email_verified=True,
        )
        db.add(owner)
        db.flush()

    def ensure_workspace(slug, name):
        tenant = db.query(Tenant).filter_by(slug=slug).first()
        if not tenant:
            tenant = Tenant(
                name=name,
                slug=slug,
                organization_type="Education",
                official_email=owner.email,
                verification="verified",
                status="active",
                created_by_user_id=owner.id,
                public_discoverable=True,
                public_portal_enabled=True,
            )
            db.add(tenant)
            db.flush()
            db.add(Membership(tenant_id=tenant.id, user_id=owner.id, role="owner"))

        return tenant

    tenant = ensure_workspace("qa-exchange", "Exchange QA")
    ensure_workspace("qa-library", "Library QA")

    reviewer = db.query(User).filter_by(firebase_uid="e2e-reviewer").first()
    if not reviewer:
        reviewer = User(
            firebase_uid="e2e-reviewer",
            email="reviewer@example.test",
            full_name="Browser reviewer",
            email_verified=True,
        )
        db.add(reviewer)
        db.flush()
    if (
        not db.query(Membership)
        .filter_by(tenant_id=tenant.id, user_id=reviewer.id)
        .first()
    ):
        db.add(Membership(tenant_id=tenant.id, user_id=reviewer.id, role="reviewer"))

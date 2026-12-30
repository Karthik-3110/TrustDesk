"""Never run the integration suite with the application's database defaults."""

import os
import tempfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

from document_helpers import BASE
from fastapi.testclient import TestClient

if os.getenv("APP_ENV") != "test" or not os.getenv("POSTGRES_DB", "").endswith("_test"):
    raise RuntimeError("Use APP_ENV=test and an isolated POSTGRES_DB ending in _test.")

_storage = tempfile.TemporaryDirectory(prefix="td_test_")
os.environ["TRUSTDESK_STORAGE_ROOT"] = str(Path(_storage.name).resolve())

# Each test owns its request quota. Preserve the production middleware and
# exercise the actual limit separately in the rate-limit regression test.
import pytest
from trust_helpers import admin_headers

from app.api.exchange import now
from app.core.request_controls import RequestControls
from app.db.database import SessionLocal
from app.db.models import Membership, Tenant, User
from app.main import app


@pytest.fixture(autouse=True)
def fresh_quota():
    layer = app.middleware_stack
    while layer is not None:
        if isinstance(layer, RequestControls):
            layer.clients.clear()
        layer = getattr(layer, "app", None)


@pytest.fixture
def workspace(monkeypatch):
    seed = uuid4().hex[:10]

    def identity(token):
        return {
            "uid": seed + token,
            "email": f"{seed}{token}@example.org",
            "email_verified": True,
            "name": token,
        }

    monkeypatch.setattr("app.core.security.verify_firebase_id_token", identity)
    with TestClient(app) as api:
        headers = {
            role: {"Authorization": "Bearer " + role}
            for role in ("owner", "guest", "member", "stranger")
        }
        users = {
            role: api.post("/api/auth/session", headers=h).json()["id"]
            for role, h in headers.items()
        }
        headers["platform"] = admin_headers(api)
        org = api.post(
            "/api/organizations",
            headers=headers["platform"],
            json={
                "official_email": seed + "owner@example.org",
                "name": "QA " + seed,
                "organization_type": "Education",
            },
        ).json()
        with SessionLocal.begin() as db:
            db.get(Tenant, org["tenant_id"]).verification = "verified"
            db.add(
                Membership(
                    user_id=users["member"],
                    tenant_id=org["tenant_id"],
                    role="member",
                    status="active",
                )
            )
        yield api, headers, org


@pytest.fixture
def flow(workspace, monkeypatch):
    client, h, org = workspace
    out = Mock()
    monkeypatch.setattr("app.api.exchange.send_mail", out)
    path = BASE + "/organizations/" + org["organization_id"]

    def call(url, role="owner", body=None, status=None, method=None, **kwargs):
        response = client.request(
            method or ("POST" if body is not None or kwargs else "GET"),
            url,
            headers=h[role],
            json=body,
            **kwargs,
        )
        assert response.status_code == status if status else response.is_success, (
            url,
            response.status_code,
            response.text[:500],
        )
        return response.json()

    with SessionLocal.begin() as db:
        t = db.get(Tenant, org["tenant_id"])
        t.public_discoverable = t.public_portal_enabled = True
        seed = db.get(User, t.created_by_user_id).firebase_uid.removesuffix("owner")
        users = {
            u.full_name: u.id
            for u in db.query(User).filter(User.firebase_uid.startswith(seed))
        }
        call.client = client
        call.email = db.get(User, users["guest"]).email
        call.owner = users["owner"]
        call.tid = t.id
    req = {"name": "Resume", "mb": 1, "files": 1, "formats": ["pdf"]}
    body = {
        "title": "Exchange " + seed,
        "category": "Recruitment",
        "description": "Apply here",
        "visibility": "PUBLIC",
        "deadline": (now() + timedelta(days=2)).isoformat(),
        "requirements": [req, {**req, "name": "Certificate", "required": False}],
    }
    call.mail = out
    return call, path, body

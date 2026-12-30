import os
import secrets
import uuid
from unittest.mock import patch

from app.core.config import settings
from app.core.superadmin import attempt_limiter


def admin_headers(client):
    attempt_limiter.reset()
    password = os.getenv("TD_TEST_ADMIN_PASSWORD", "Test-Only!Account12345")
    if client.get("/api/superadmin/status").json()["initialized"]:
        result = client.post("/api/superadmin/login", json={"password": password})
    else:
        key = secrets.token_hex(20)
        original = settings.superadmin_setup_key
        try:
            settings.superadmin_setup_key = key
            result = client.post(
                "/api/superadmin/setup",
                json={"setup_key": key, "password": password, "confirm_password": password},
            )
        finally:
            settings.superadmin_setup_key = original
    assert result.is_success, result.text
    return {"X-SuperAdmin-Token": result.json()["session_token"]}


def ready(client, rid, user, admin):
    seed = "td" + secrets.token_hex(10)
    fields = {
        "display_name": seed,
        "legal_name": seed,
        "organization_type": "Startup",
        "industry": "Tech",
        "country": "IN",
        "description": "Training",
        "address": "Office",
        "domain": seed + ".com",
        "email": "a@" + seed + ".com",
        "contact_email": "b@" + seed + ".com",
        "applicant": "A",
        "designation": "Partner",
        "relationship": "Partner",
        "identifier_type": "Other",
        "identifier": seed,
    }
    path = "/api/applications/" + rid
    result = client.put(path, headers=user, json={"fields": fields})
    assert result.is_success, result.text

    def post(action, body=None):
        res = client.post(path + "/" + action, json=body, headers=user)
        assert res.is_success, res.text
        return res.json()

    post("begin")
    with patch("app.services.trust.send_code") as smtp:
        post("email/issue")
        post("email/verify", {"code": smtp.call_args.args[1]})
    post("submit")


def create_verified_user(client, prefix: str) -> dict:
    uid = f"test_{prefix}_{uuid.uuid4().hex[:10]}"
    claims = {
        "uid": uid,
        "email": f"{uid}@example.com",
        "email_verified": True,
        "name": f"Test {prefix.upper()}",
    }
    with patch("app.core.security.verify_firebase_id_token", return_value=claims):
        res = client.post(
            "/api/auth/session",
            headers={"Authorization": f"Bearer token-{uid}"},
        )
        assert res.status_code == 200, res.text
        return res.json()

import os
import secrets
from types import SimpleNamespace
from unittest.mock import patch

from app.core.config import settings
from app.core.superadmin import attempt_limiter


def admin_headers(client):
    attempt_limiter.reset()
    password = os.getenv("TD_TEST_ADMIN_PASSWORD", "Test-Only!Account12345")
    if client.get("/api/superadmin/status").json()["initialized"]:
        result = client.post("/api/superadmin/login", json=dict(password=password))
    else:
        key = secrets.token_hex(20)
        original = settings.superadmin_setup_key
        try:
            settings.superadmin_setup_key = key
            result = client.post(
                "/api/superadmin/setup",
                json=dict(setup_key=key, password=password, confirm_password=password),
            )
        finally:
            settings.superadmin_setup_key = original
    assert result.is_success, result.text
    return {"X-SuperAdmin-Token": result.json()["session_token"]}


def ready(client, rid, user, admin):
    seed = "td" + secrets.token_hex(10)
    fields = dict(
        display_name=seed,
        legal_name=seed,
        organization_type="Startup",
        industry="Tech",
        country="IN",
        description="Training",
        address="Office",
        domain=seed + ".com",
        email="a@" + seed + ".com",
        contact_email="b@" + seed + ".com",
        applicant="A",
        designation="Partner",
        relationship="Partner",
        identifier_type="Other",
        identifier=seed,
    )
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
    txt = post("domain/issue")["txt"]
    with patch("dns.resolver.resolve", return_value=[SimpleNamespace(strings=[txt.encode()])]):
        post("domain/verify", {})
    post("submit")
    for action in ["legal", "authorization"]:
        res = client.post(
            "/api/admin/applications/" + rid + "/review",
            headers=admin,
            json=dict(
                action=action,
                registry="registry",
                discrepancies="none",
                note="confirmed",
                confirmation="confirmed by officer",
            ),
        )
        assert res.is_success, res.text

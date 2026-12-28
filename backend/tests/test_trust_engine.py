import os
import secrets
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID

from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.database import SessionLocal
from app.db.models import Challenge, PlatformAdmin, Tenant
from app.main import app
from app.services.trust import now


def test_verification_and_tenant_boundaries(monkeypatch):
    seed = "td" + secrets.token_hex(6)

    def identity(token):
        return dict(
            uid=seed + token, email=seed + token + "@example.com", name=token, email_verified=True
        )

    api = TestClient(app)
    owner, member, other = [{"Authorization": "Bearer " + x} for x in ["owner", "member", "other"]]
    monkeypatch.setattr(settings, "superadmin_setup_key", seed)
    with (
        patch("app.core.security.verify_firebase_id_token", side_effect=identity),
        patch("app.services.trust.send_code") as smtp,
    ):
        users = [api.post("/api/auth/session", headers=h).json() for h in [owner, member, other]]
        password = os.getenv("TD_TEST_ADMIN_PASSWORD", "Test-Only!Account12345")
        with SessionLocal() as db:
            initialized = db.get(PlatformAdmin, 1)
        login = (
            api.post("/api/superadmin/login", json=dict(password=password))
            if initialized
            else api.post(
                "/api/superadmin/setup",
                json=dict(password=password, confirm_password=password, setup_key=seed),
            )
        )
        assert login.is_success, login.text
        admin = {"X-SuperAdmin-Token": login.json()["session_token"]}
        assert api.get("/api/admin/reports", headers=owner).status_code in [401, 403]
        fields = dict(
            display_name=seed,
            legal_name=seed,
            organization_type="LLP",
            industry="Tech",
            country="India",
            description="Training",
            address="Office",
            domain=seed + ".com",
            email="a@" + seed + ".com",
            contact_email="b@" + seed + ".com",
            applicant="A",
            designation="Partner",
            relationship="Partner",
            identifier_type="LLPIN",
            identifier="".join(secrets.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(3))
            + "-"
            + str(secrets.randbelow(10000)).zfill(4),
        )

        def post(url, data=None, h=owner, status=200):
            res = api.post(url, json=data, headers=h)
            assert res.status_code == status, (url, res.text)
            return res.json()

        rid = post("/api/applications", {"fields": fields})["id"]
        path = "/api/applications/" + rid
        approve = "/api/admin/organization-requests/" + rid + "/approve"
        review = "/api/admin/applications/" + rid + "/review"
        post(path + "/submit", status=409)
        post(path + "/begin")
        post(approve, {}, admin, 409)
        post(path + "/email/issue")
        code = smtp.call_args.args[1]
        post(path + "/email/issue", status=429)
        with SessionLocal() as db:
            c = db.query(Challenge).filter_by(request_id=UUID(rid)).one()
            assert code != c.digest
            c.expires_at = now() - timedelta(seconds=1)
            c.created_at = now() - timedelta(minutes=2)
            db.commit()
        post(path + "/email/verify", dict(code=code), status=409)
        post(path + "/email/issue")
        code = smtp.call_args.args[1]
        post(path + "/email/verify", dict(code=code))
        post(path + "/email/verify", dict(code=code), status=409)
        txt = post(path + "/domain/issue")["txt"]
        with patch(
            "dns.resolver.resolve", return_value=[SimpleNamespace(strings=[txt.encode() + b"extra"])]
        ):
            post(path + "/domain/verify", {}, status=422)
        with patch("dns.resolver.resolve", return_value=[SimpleNamespace(strings=[txt.encode()])]):
            post(path + "/domain/verify", {})
        post(path + "/submit")
        post(
            review,
            dict(action="legal", registry="manual registry", discrepancies="none", note="checked"),
            admin,
        )
        post(
            review,
            dict(action="authorization", confirmation="Called independently", note="confirmed"),
            admin,
        )
        item = post(approve, {}, admin)
        org = item["approved_organization_id"]
        base = "/api/organizations/" + org
        assert api.get(base + "/overview", headers=owner).is_success
        assert api.get(base + "/documents", headers=other).status_code == 403
        inv = post(
            base + "/invitations", dict(invited_email=users[1]["email"], role="admin"), status=201
        )
        accept = "/api/me/invitations/" + inv["id"] + "/accept"
        post(accept, {}, other, 403)
        post(accept, {}, member)
        post(base + "/invitations", dict(invited_email=users[2]["email"], role="admin"), member, 403)
        post(base + "/leave", {}, owner, 409)
        invitation = post(
            base + "/invitations", dict(invited_email=users[2]["email"], role="publisher"), member, 201
        )
        post(base + "/invitations/" + invitation["id"] + "/resend", {}, member)
        post("/api/me/invitations/" + invitation["id"] + "/accept", {}, other)
        assert api.get(base + "/audit", headers=other).status_code == 403
        assert api.get(base, headers=other).json()["role"] == "publisher"
        change = base + "/members/" + users[2]["id"] + "/role"
        assert api.patch(change, headers=other, json={"role": "admin"}).status_code == 403
        assert api.patch(change, headers=member, json={"role": "admin"}).status_code == 403
        assert api.patch(change, headers=member, json={"role": "document_manager"}).is_success
        assert (
            api.post(
                base + "/documents/missing/publish",
                headers=other,
                json={"public_title": "Test", "public_description": "Details"},
            ).status_code
            == 403
        )
        assert api.get("/api/public/organizations/" + seed).is_success
        post(
            "/api/public/organizations/" + seed + "/reports",
            dict(kind="impersonation", message="Please investigate"),
            other,
        )
        assert api.get("/api/admin/reports", headers=admin).json()[0]["organization"] == org
        post(base + "/transfer/" + users[1]["id"], {}, owner)
        assert api.get(base, headers=member).json()["role"] == "owner"
        post(base + "/leave", {}, owner)
        assert api.get(base, headers=owner).status_code == 403
        assert api.get(base + "/audit", headers=member).is_success
        assert api.get("/api/me/feed", headers=member).is_success
        assert api.patch(
            "/api/admin/organizations/" + org + "/status?state=suspended", headers=admin
        ).is_success
        assert api.get(base, headers=member).status_code == 403
        assert api.get("/api/public/organizations/" + seed).status_code == 404
        with SessionLocal() as db:
            assert db.query(Tenant).filter_by(organization_id=org).one().verification == "verified"


def test_evidence_privacy_and_resubmission(monkeypatch):
    import pymupdf
    from trust_helpers import admin_headers

    name = "case" + secrets.token_hex(10)

    def identity(token):
        return dict(
            uid=name + token, email=name + token + "@example.org", name=token, email_verified=True
        )

    monkeypatch.setattr("app.core.security.verify_firebase_id_token", identity)
    user = {"Authorization": "Bearer user"}
    other = {"Authorization": "Bearer other"}
    with TestClient(app) as client:
        admin = admin_headers(client)
        for h in (user, other):
            assert client.post("/api/auth/session", headers=h).is_success
        fields = dict(
            display_name=name,
            legal_name=name,
            organization_type="Startup",
            industry="Tech",
            country="IN",
            description="Training",
            address="Office",
            domain="gmail.com",
            email=name + "@gmail.com",
            contact_email=name + "@gmail.com",
            applicant="A",
            designation="CEO",
            relationship="Director",
            identifier_type="Other",
            identifier=name,
        )
        rid = client.post("/api/applications", headers=user, json={"fields": fields}).json()["id"]
        path = "/api/applications/" + rid
        assert client.post(path + "/begin", headers=user).status_code == 422
        del fields["domain"]
        assert client.put(path, json={"fields": fields}, headers=other).status_code == 404
        assert client.put(path, json={"fields": fields}, headers=user).is_success
        assert client.post(path + "/begin", headers=user).is_success
        monkeypatch.delenv("TRUST_SMTP_HOST", raising=False)
        missing = client.post(path + "/email/issue", headers=user)
        assert missing.status_code == 503 and "TRUST_SMTP_HOST" in missing.text
        with patch("app.services.trust.send_code") as send:
            assert client.post(path + "/email/issue", headers=user).is_success
            assert client.post(
                path + "/email/verify", headers=user, json={"code": send.call_args.args[1]}
            ).is_success
        assert client.post(path + "/submit", headers=user).status_code == 409
        with pymupdf.open() as doc:
            doc.new_page().insert_text(
                (35, 35), "Annual leave policy for staff. Employees receive twenty days of annual leave."
            )
            data = doc.tobytes()
        result = client.post(
            path + "/evidence",
            headers=user,
            files={"file": ("authorization.pdf", data, "application/pdf")},
        )
        assert result.json() == {"scan": "safe"}, result.text
        assert client.post(path + "/submit", headers=user).is_success
        item = client.get("/api/organization-requests/" + rid, headers=user).json()
        evidence = "/api/admin/applications/" + rid + "/evidence/" + item["evidence"][0]["id"]
        assert client.get(evidence, headers=other).status_code == 401
        assert client.get(evidence, headers=admin).content == data
        assert client.post(
            "/api/admin/applications/" + rid + "/review",
            headers=admin,
            json={"action": "more", "note": "Attach an authorization letter"},
        ).is_success
        assert client.put(path, json={"fields": fields}, headers=user).is_success
        assert client.post(path + "/submit", headers=user).status_code == 409
        assert client.post(path + "/withdraw", headers=user).is_success
        assert client.post(path + "/begin", headers=user).status_code == 409


def test_duplicate_detection_and_legacy_visibility():
    from app.db.models import OrganizationRequest
    from app.services.public_library_service import _public_org_filter
    from app.services.trust import flags

    with SessionLocal() as db:
        row = db.query(OrganizationRequest).filter_by(stage="approved").first()
        if not row:
            from app.db.models import User

            u = User(
                full_name="Fixture",
                email=secrets.token_hex(10) + "@example.com",
                firebase_uid=secrets.token_hex(10),
            )
            db.add(u)
            db.flush()
            row = OrganizationRequest(
                requested_by_user_id=u.id,
                organization_name="Fixture",
                organization_type="Startup",
                official_email=u.email,
                designation="CEO",
                purpose="test",
                stage="approved",
                status="approved",
                application=dict(
                    country="IN", legal_name="Acme", identifier="AAA-1234", domain="example.com"
                ),
            )
            db.add(row)
            db.flush()
        copy = OrganizationRequest(organization_name=row.organization_name, application=row.application)
        assert {"Duplicate registration", "Similar legal name", "Shared domain"} <= set(flags(db, copy))
        assert not db.query(Tenant).filter(Tenant.verification == "legacy", _public_org_filter()).first()

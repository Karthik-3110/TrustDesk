from trust_helpers import admin_headers, ready
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db.database import SessionLocal
from app.db.models import (
    AuditLog,
    Invitation,
    Membership,
    OrganizationRequest,
    Tenant,
    User,
)
from app.main import app

client = TestClient(app)


def _create_verified_user(prefix: str) -> dict:
    uid = f"test_inapp_{prefix}_{uuid.uuid4().hex[:10]}"
    claims = {
        "uid": uid,
        "email": f"{uid}@example.com",
        "email_verified": True,
        "name": f"InApp {prefix.upper()}",
    }
    with patch("app.core.security.verify_firebase_id_token", return_value=claims):
        res = client.post(
            "/api/auth/session",
            headers={"Authorization": f"Bearer token-{uid}"},
        )
        assert res.status_code == 200, res.text
        return res.json()


def _cleanup(
    *,
    request_ids: list[str],
    tenant_ids: list[str],
    user_uids: list[str],
) -> None:
    db = SessionLocal()
    try:
        if request_ids:
            req_uuids = [uuid.UUID(r) for r in request_ids]
            from app.db.models import Challenge, Notification

            db.query(Challenge).filter(Challenge.request_id.in_(req_uuids)).delete()
            db.query(Notification).filter(
                Notification.user_id.in_(db.query(User.id).filter(User.firebase_uid.in_(user_uids)))
            ).delete(synchronize_session=False)
            db.query(OrganizationRequest).filter(
                OrganizationRequest.id.in_(req_uuids)
            ).delete(synchronize_session=False)
            db.query(AuditLog).filter(
                AuditLog.entity_id.in_(request_ids)
            ).delete(synchronize_session=False)
        if tenant_ids:
            db.query(AuditLog).filter(AuditLog.tenant_id.in_(tenant_ids)).delete(
                synchronize_session=False
            )
            db.query(Invitation).filter(Invitation.tenant_id.in_(tenant_ids)).delete(
                synchronize_session=False
            )
            db.query(Membership).filter(Membership.tenant_id.in_(tenant_ids)).delete(
                synchronize_session=False
            )
            db.query(Tenant).filter(Tenant.id.in_(tenant_ids)).delete(
                synchronize_session=False
            )
        if user_uids:
            db.query(User).filter(User.firebase_uid.in_(user_uids)).delete(
                synchronize_session=False
            )
        db.commit()

        for seq, col, table, prefix in [
            ("user_code_seq", "id", "users", "U"),
            ("tenant_id_seq", "id", "tenants", "T"),
            ("organization_id_seq", "organization_id", "tenants", "O"),
        ]:
            db.execute(
                text(
                    f"""
                    SELECT setval(
                        '{seq}',
                        GREATEST(
                            COALESCE(
                                (SELECT MAX(SUBSTRING({col} FROM 2)::bigint)
                                 FROM {table}
                                 WHERE {col} ~ '^{prefix}[0-9]+$'),
                                0
                            ),
                            1
                        ),
                        EXISTS (SELECT 1 FROM {table})
                    );
                    """
                )
            )
        db.commit()
    finally:
        db.close()


def test_in_app_invitations_and_owner_member_management():
    superadmin = _create_verified_user("superadmin")
    owner_a = _create_verified_user("owner_a")
    owner_b = _create_verified_user("owner_b")
    invitee = _create_verified_user("invitee")
    outsider = _create_verified_user("outsider")

    created_requests: list[str] = []
    created_tenants: list[str] = []

    def fake_verify(token: str) -> dict:
        uid = token.removeprefix("token-")
        return {
            "uid": uid,
            "email": f"{uid}@example.com",
            "email_verified": True,
            "name": f"User {uid[-4:]}",
        }

    try:
        with patch("app.core.security.verify_firebase_id_token", side_effect=fake_verify):
            h_super = admin_headers(client)
            h_oa = {"Authorization": f"Bearer token-{owner_a['firebase_uid']}"}
            h_ob = {"Authorization": f"Bearer token-{owner_b['firebase_uid']}"}
            h_inv = {"Authorization": f"Bearer token-{invitee['firebase_uid']}"}
            h_out = {"Authorization": f"Bearer token-{outsider['firebase_uid']}"}

            # 1. Submit and approve Org A and Org B
            req_a = client.post(
                "/api/organization-requests",
                json={
                    "organization_name": f"Alpha InApp {uuid.uuid4().hex[:6]}",
                    "organization_type": "Enterprise",
                    "official_email": "alpha@example.com",
                    "designation": "CEO",
                    "purpose": "Alpha onboarding",
                },
                headers=h_oa,
            )
            assert req_a.status_code == 201
            created_requests.append(req_a.json()["id"])

            req_b = client.post(
                "/api/organization-requests",
                json={
                    "organization_name": f"Beta InApp {uuid.uuid4().hex[:6]}",
                    "organization_type": "Startup",
                    "official_email": "beta@example.com",
                    "designation": "CTO",
                    "purpose": "Beta onboarding",
                },
                headers=h_ob,
            )
            assert req_b.status_code == 201
            created_requests.append(req_b.json()["id"])

            for rid, h in zip(created_requests, [h_oa, h_ob]):
                ready(client, rid, h, h_super)
            app_a = client.post(
                f"/api/admin/organization-requests/{req_a.json()['id']}/approve",
                headers=h_super,
            ).json()
            app_b = client.post(
                f"/api/admin/organization-requests/{req_b.json()['id']}/approve",
                headers=h_super,
            ).json()
            org_a_id = app_a["approved_organization_id"]
            org_b_id = app_b["approved_organization_id"]
            created_tenants.extend([app_a["approved_tenant_id"], app_b["approved_tenant_id"]])

            # 2. Inviting an unregistered email is rejected (404)
            assert (
                client.post(
                    f"/api/organizations/{org_a_id}/invitations",
                    json={"invited_email": "not.registered@example.com", "role": "member"},
                    headers=h_oa,
                ).status_code
                == 404
            )

            # 3. Owner A and Owner B both invite the same registered invitee (no manual token returned)
            inv_a = client.post(
                f"/api/organizations/{org_a_id}/invitations",
                json={"invited_email": invitee["email"], "role": "member"},
                headers=h_oa,
            )
            assert inv_a.status_code == 201, inv_a.text
            assert "invitation_token" not in inv_a.json()
            assert inv_a.json()["status"] == "pending"
            inv_a_id = inv_a.json()["id"]

            inv_b = client.post(
                f"/api/organizations/{org_b_id}/invitations",
                json={"invited_email": invitee["email"], "role": "reviewer"},
                headers=h_ob,
            )
            assert inv_b.status_code == 201, inv_b.text
            inv_b_id = inv_b.json()["id"]

            # Duplicate pending invitation rejected
            assert (
                client.post(
                    f"/api/organizations/{org_a_id}/invitations",
                    json={"invited_email": invitee["email"], "role": "admin"},
                    headers=h_oa,
                ).status_code
                == 409
            )

            # No membership created before acceptance
            assert client.get("/api/organizations", headers=h_inv).json() == []

            # 4. Invitee logs in and sees both pending invitations in GET /api/me/invitations
            my_invs = client.get("/api/me/invitations", headers=h_inv)
            assert my_invs.status_code == 200
            inv_ids = {i["id"] for i in my_invs.json()}
            assert {inv_a_id, inv_b_id} <= inv_ids

            # Outsider cannot accept or reject invitee's invitation
            assert client.post(f"/api/me/invitations/{inv_a_id}/accept", headers=h_out).status_code == 403
            assert client.post(f"/api/me/invitations/{inv_a_id}/reject", headers=h_out).status_code == 403

            # 5. Invitee accepts Org A invitation -> becomes 'member' of Org A
            acc_a = client.post(f"/api/me/invitations/{inv_a_id}/accept", headers=h_inv)
            assert acc_a.status_code == 200, acc_a.text
            assert acc_a.json()["organization_id"] == org_a_id
            assert acc_a.json()["role"] == "member"

            # Cannot accept twice
            assert client.post(f"/api/me/invitations/{inv_a_id}/accept", headers=h_inv).status_code == 409

            # Org A now appears in invitee's organization list
            inv_orgs = client.get("/api/organizations", headers=h_inv).json()
            assert [o["organization_id"] for o in inv_orgs] == [org_a_id]

            # 6. Invitee rejects Org B invitation -> no membership created, Owner B sees 'rejected'
            rej_b = client.post(f"/api/me/invitations/{inv_b_id}/reject", headers=h_inv)
            assert rej_b.status_code == 200, rej_b.text
            assert rej_b.json()["status"] == "rejected"
            assert client.get(f"/api/organizations/{org_b_id}", headers=h_inv).status_code == 403

            owner_b_invs = client.get(f"/api/organizations/{org_b_id}/invitations", headers=h_ob).json()
            assert any(i["id"] == inv_b_id and i["status"] == "rejected" for i in owner_b_invs)

            # Pending list for invitee is now empty
            assert client.get("/api/me/invitations", headers=h_inv).json() == []

            # 7. Member cannot manage invitations or roles; cross-org access blocked
            assert (
                client.post(
                    f"/api/organizations/{org_a_id}/invitations",
                    json={"invited_email": outsider["email"], "role": "member"},
                    headers=h_inv,
                ).status_code
                == 403
            )
            assert client.get(f"/api/organizations/{org_a_id}/invitations", headers=h_ob).status_code == 403
            assert client.get("/api/admin/organization-requests", headers=h_oa).status_code == 401

            # 8. Owner A changes invitee's role and removes invitee
            role_res = client.patch(
                f"/api/organizations/{org_a_id}/members/{invitee['id']}/role",
                json={"role": "reviewer"},
                headers=h_oa,
            )
            assert role_res.status_code == 200
            assert role_res.json()["role"] == "reviewer"

            assert (
                client.delete(
                    f"/api/organizations/{org_a_id}/members/{invitee['id']}",
                    headers=h_oa,
                ).status_code
                == 204
            )
            assert client.get(f"/api/organizations/{org_a_id}", headers=h_inv).status_code == 403

            # 9. Expired invitation cannot be accepted
            inv_exp = client.post(
                f"/api/organizations/{org_a_id}/invitations",
                json={"invited_email": outsider["email"], "role": "member"},
                headers=h_oa,
            )
            assert inv_exp.status_code == 201
            exp_id = inv_exp.json()["id"]
            db = SessionLocal()
            try:
                db_inv = db.query(Invitation).filter(Invitation.id == uuid.UUID(exp_id)).first()
                db_inv.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
                db.commit()
            finally:
                db.close()
            assert client.post(f"/api/me/invitations/{exp_id}/accept", headers=h_out).status_code == 410
    finally:
        _cleanup(
            request_ids=created_requests,
            tenant_ids=created_tenants,
            user_uids=[
                superadmin["firebase_uid"],
                owner_a["firebase_uid"],
                owner_b["firebase_uid"],
                invitee["firebase_uid"],
                outsider["firebase_uid"],
            ],
        )


if __name__ == "__main__":
    test_in_app_invitations_and_owner_member_management()
    print("ALL_IN_APP_INVITATION_TESTS_PASSED")

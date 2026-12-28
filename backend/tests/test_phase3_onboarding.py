from trust_helpers import admin_headers, ready
import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db.database import SessionLocal
from app.db.models import (
    AuditLog,
    Membership,
    OrganizationRequest,
    Tenant,
    User,
)
from app.main import app

client = TestClient(app)


def _create_verified_user(prefix: str) -> dict:
    uid = f"test_p3_{prefix}_{uuid.uuid4().hex[:10]}"
    claims = {
        "uid": uid,
        "email": f"{uid}@example.com",
        "email_verified": True,
        "name": f"P3 {prefix.upper()}",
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
    admin_user_ids: list[str],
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
            from app.db.models import Invitation

            db.query(Invitation).filter(Invitation.tenant_id.in_(tenant_ids)).delete()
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


def test_admin_controlled_onboarding_and_member_management():
    requester = _create_verified_user("requester")
    admin_user = _create_verified_user("admin")
    member_user = _create_verified_user("member")
    outsider = _create_verified_user("outsider")

    created_requests: list[str] = []
    created_tenants: list[str] = []

    platform = admin_headers(client)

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
            h_req = {"Authorization": f"Bearer token-{requester['firebase_uid']}"}
            h_admin = platform
            h_mem = {"Authorization": f"Bearer token-{member_user['firebase_uid']}"}
            h_out = {"Authorization": f"Bearer token-{outsider['firebase_uid']}"}

            # 1. Normal user cannot create organization directly
            assert (
                client.post(
                    "/api/organizations",
                    json={"name": "Unauthorized Direct Org"},
                    headers=h_req,
                ).status_code
                == 401
            )

            # 2. Requester submits organization request -> pending, NO org/tenant created
            org_name = f"Delta Security {uuid.uuid4().hex[:6]}"
            sub_res = client.post(
                "/api/organization-requests",
                json={
                    "organization_name": org_name,
                    "organization_type": "Enterprise",
                    "official_email": "security@delta.example.com",
                    "website": "https://delta.example.com",
                    "contact_person": "Requester One",
                    "contact_email": requester["email"],
                    "designation": "Security Lead",
                    "description": "Enterprise compliance workspace",
                    "purpose": "Manage trusted compliance reviews",
                },
                headers=h_req,
            )
            assert sub_res.status_code == 201, sub_res.text
            req_data = sub_res.json()
            created_requests.append(req_data["id"])
            assert req_data["status"] == "pending"
            assert req_data["approved_organization_id"] is None
            assert req_data["approved_tenant_id"] is None

            # Verify /api/organization-requests/my returns requester's submission
            my_res = client.get("/api/organization-requests/my", headers=h_req)
            assert my_res.status_code == 200
            assert any(r["id"] == req_data["id"] for r in my_res.json())

            # Verify NO tenant was created while pending
            db = SessionLocal()
            try:
                assert (
                    db.query(Tenant).filter(Tenant.name == org_name).first() is None
                )
            finally:
                db.close()

            # 3. Normal user cannot approve/reject or access admin APIs
            assert client.get("/api/admin/organization-requests", headers=h_req).status_code == 401
            assert (
                client.post(
                    f"/api/admin/organization-requests/{req_data['id']}/approve",
                    headers=h_req,
                ).status_code
                == 401
            )

            # 4. Admin approves pending request -> creates Oxxx and Txxx + owner membership
            ready(client, req_data["id"], h_req, h_admin)
            app_res = client.post(
                f"/api/admin/organization-requests/{req_data['id']}/approve",
                json={"review_notes": "Verified"},
                headers=h_admin,
            )
            assert app_res.status_code == 200, app_res.text
            approved = app_res.json()
            assert approved["status"] == "approved"
            assert re.match(r"^O\d{3,}$", approved["approved_organization_id"])
            assert re.match(r"^T\d{3,}$", approved["approved_tenant_id"])
            created_tenants.append(approved["approved_tenant_id"])
            org_id = approved["approved_organization_id"]

            # Duplicate approval prevented
            assert (
                client.post(
                    f"/api/admin/organization-requests/{req_data['id']}/approve",
                    headers=h_admin,
                ).status_code
                == 409
            )

            # 5. Rejection without reason (optional) creates NO org/tenant
            rej_org_name = f"Rejected Org {uuid.uuid4().hex[:6]}"
            rej_sub = client.post(
                "/api/organization-requests",
                json={
                    "organization_name": rej_org_name,
                    "organization_type": "Startup",
                    "official_email": "info@rejected.example.com",
                    "designation": "Founder",
                    "purpose": "Testing rejection workflow",
                },
                headers=h_req,
            )
            assert rej_sub.status_code == 201
            rej_id = rej_sub.json()["id"]
            created_requests.append(rej_id)

            rej_res = client.post(
                f"/api/admin/organization-requests/{rej_id}/reject",
                json={"review_notes": "Insufficient evidence"},
                headers=h_admin,
            )
            assert rej_res.status_code == 200
            assert rej_res.json()["status"] == "rejected"
            db = SessionLocal()
            try:
                assert (
                    db.query(Tenant).filter(Tenant.name == rej_org_name).first()
                    is None
                )
            finally:
                db.close()

            # 6. Admin lists approved organizations and manages members
            admin_orgs = client.get("/api/admin/organizations", headers=h_admin)
            assert admin_orgs.status_code == 200
            assert any(o["organization_id"] == org_id for o in admin_orgs.json())

            # Normal user or owner cannot call admin member-management endpoints
            assert (
                client.post(
                    f"/api/admin/organizations/{org_id}/members",
                    json={"user_id": member_user["id"], "role": "member"},
                    headers=h_req,
                ).status_code
                == 401
            )

            # Admin adds member_user with role 'member'
            add_res = client.post(
                f"/api/admin/organizations/{org_id}/members",
                json={"user_id": member_user["id"], "role": "member"},
                headers=h_admin,
            )
            assert add_res.status_code == 201, add_res.text
            assert add_res.json()["role"] == "member"

            invitation = client.get("/api/me/invitations", headers=h_mem).json()[0]
            assert client.post(
                "/api/me/invitations/" + invitation["id"] + "/accept", headers=h_mem
            ).is_success
            # Duplicate membership rejected with 409
            assert (
                client.post(
                    f"/api/admin/organizations/{org_id}/members",
                    json={"user_id": member_user["id"], "role": "admin"},
                    headers=h_admin,
                ).status_code
                == 409
            )

            # Admin updates member_user role to 'reviewer'
            role_res = client.patch(
                f"/api/admin/organizations/{org_id}/members/{member_user['id']}",
                json={"role": "reviewer"},
                headers=h_admin,
            )
            assert role_res.status_code == 200, role_res.text
            assert role_res.json()["role"] == "reviewer"

            # Tenant isolation: member_user can access org, outsider gets 403
            assert client.get(f"/api/organizations/{org_id}", headers=h_mem).status_code == 200
            assert client.get(f"/api/organizations/{org_id}", headers=h_out).status_code == 403

            # Last active owner cannot be demoted or removed
            assert (
                client.patch(
                    f"/api/admin/organizations/{org_id}/members/{requester['id']}",
                    json={"role": "member"},
                    headers=h_admin,
                ).status_code
                == 409
            )
            assert (
                client.delete(
                    f"/api/admin/organizations/{org_id}/members/{requester['id']}",
                    headers=h_admin,
                ).status_code
                == 409
            )

            # Admin removes member_user cleanly -> member_user loses access (403)
            assert (
                client.delete(
                    f"/api/admin/organizations/{org_id}/members/{member_user['id']}",
                    headers=h_admin,
                ).status_code
                == 204
            )
            assert client.get(f"/api/organizations/{org_id}", headers=h_mem).status_code == 403
    finally:
        _cleanup(
            request_ids=created_requests,
            tenant_ids=created_tenants,
            admin_user_ids=[admin_user["id"]],
            user_uids=[
                requester["firebase_uid"],
                admin_user["firebase_uid"],
                member_user["firebase_uid"],
                outsider["firebase_uid"],
            ],
        )


def test_concurrent_admin_approvals_never_duplicate_o_or_t_ids():
    requester = _create_verified_user("conc_req")
    admin_user = _create_verified_user("conc_adm")
    created_requests: list[str] = []
    created_tenants: list[str] = []

    platform = admin_headers(client)

    def fake_verify(token: str) -> dict:
        uid = token.removeprefix("token-")
        return {
            "uid": uid,
            "email": f"{uid}@example.com",
            "email_verified": True,
            "name": f"Conc {uid[-4:]}",
        }

    try:
        with patch("app.core.security.verify_firebase_id_token", side_effect=fake_verify):
            h_req = {"Authorization": f"Bearer token-{requester['firebase_uid']}"}
            h_admin = platform

            for i in range(4):
                res = client.post(
                    "/api/organization-requests",
                    json={
                        "organization_name": f"Concurrent Approved {i} {uuid.uuid4().hex[:6]}",
                        "organization_type": "Enterprise",
                        "official_email": f"org{i}@example.com",
                        "designation": "Lead",
                        "purpose": "Concurrency approval test",
                    },
                    headers=h_req,
                )
                assert res.status_code == 201
                created_requests.append(res.json()["id"])

            for rid in created_requests:
                ready(client, rid, h_req, h_admin)

            def approve_one(req_id: str) -> dict:
                res = client.post(
                    f"/api/admin/organization-requests/{req_id}/approve",
                    headers=h_admin,
                )
                assert res.status_code == 200, res.text
                return res.json()

            with ThreadPoolExecutor(max_workers=4) as pool:
                results = list(pool.map(approve_one, created_requests))

            org_ids = [r["approved_organization_id"] for r in results]
            tenant_ids = [r["approved_tenant_id"] for r in results]
            created_tenants.extend(tenant_ids)
            assert len(set(org_ids)) == 4, f"Duplicate org IDs: {org_ids}"
            assert len(set(tenant_ids)) == 4, f"Duplicate tenant IDs: {tenant_ids}"
    finally:
        _cleanup(
            request_ids=created_requests,
            tenant_ids=created_tenants,
            admin_user_ids=[admin_user["id"]],
            user_uids=[requester["firebase_uid"], admin_user["firebase_uid"]],
        )


if __name__ == "__main__":
    test_admin_controlled_onboarding_and_member_management()
    test_concurrent_admin_approvals_never_duplicate_o_or_t_ids()
    print("ALL_PHASE3_TESTS_PASSED")

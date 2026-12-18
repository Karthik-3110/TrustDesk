import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db.database import SessionLocal
from app.db.models import AuditLog, Membership, PlatformAdmin, Tenant, User
from app.main import app

client = TestClient(app)


def _create_verified_user(prefix: str) -> dict:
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


def _cleanup(tenant_ids: list[str], user_uids: list[str]) -> None:
    db = SessionLocal()
    try:
        if tenant_ids:
            db.query(AuditLog).filter(AuditLog.tenant_id.in_(tenant_ids)).delete(
                synchronize_session=False
            )
            db.query(Membership).filter(Membership.tenant_id.in_(tenant_ids)).delete(
                synchronize_session=False
            )
            db.query(Tenant).filter(Tenant.id.in_(tenant_ids)).delete(
                synchronize_session=False
            )
        if user_uids:
            db.query(PlatformAdmin).filter(
                PlatformAdmin.user_id.in_(
                    db.query(User.id).filter(User.firebase_uid.in_(user_uids))
                )
            ).delete(synchronize_session=False)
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


def test_organization_foundation_and_tenant_isolation():
    assert client.get("/api/organizations").status_code == 401
    assert client.post("/api/organizations", json={"name": "NoAuth"}).status_code == 401

    user_a = _create_verified_user("org_a")
    user_b = _create_verified_user("org_b")
    admin_u = _create_verified_user("org_adm")
    created_tenant_ids: list[str] = []

    db = SessionLocal()
    try:
        db.add(PlatformAdmin(user_id=admin_u["id"], role="super_admin"))
        db.commit()
    finally:
        db.close()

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
            headers_a = {"Authorization": f"Bearer token-{user_a['firebase_uid']}"}
            headers_b = {"Authorization": f"Bearer token-{user_b['firebase_uid']}"}
            headers_adm = {"Authorization": f"Bearer token-{admin_u['firebase_uid']}"}

            # Normal user cannot create organization directly
            assert (
                client.post(
                    "/api/organizations",
                    json={"name": "Direct Org"},
                    headers=headers_a,
                ).status_code
                == 403
            )

            # Validation rejects empty name and bad website
            assert (
                client.post(
                    "/api/organizations",
                    json={"name": "   "},
                    headers=headers_adm,
                ).status_code
                == 422
            )
            assert (
                client.post(
                    "/api/organizations",
                    json={"name": "Valid Org", "website": "ftp://bad.example.com"},
                    headers=headers_adm,
                ).status_code
                == 422
            )

            # Admin creates Organization A -> sequential Oxxx / Txxx IDs, no UUID
            org_a_name = f"ABC Technologies {uuid.uuid4().hex[:6]}"
            res_a = client.post(
                "/api/organizations",
                json={
                    "name": org_a_name,
                    "description": "Primary tenant A",
                    "website": "https://abctech.example.com",
                    "organization_type": "Enterprise",
                    "role": "member",
                },
                headers=headers_adm,
            )
            assert res_a.status_code == 201, res_a.text
            org_a = res_a.json()
            created_tenant_ids.append(org_a["tenant_id"])
            assert "id" not in org_a
            assert re.match(r"^O\d{3,}$", org_a["organization_id"]), org_a["organization_id"]
            assert re.match(r"^T\d{3,}$", org_a["tenant_id"]), org_a["tenant_id"]
            assert org_a["role"] == "owner"
            assert org_a["member_count"] == 1

            # Duplicate organization name rejected with 409
            assert (
                client.post(
                    "/api/organizations",
                    json={"name": org_a_name},
                    headers=headers_adm,
                ).status_code
                == 409
            )

            # Admin creates Organization B
            org_b_name = f"XYZ Solutions {uuid.uuid4().hex[:6]}"
            res_b = client.post(
                "/api/organizations",
                json={
                    "name": org_b_name,
                    "description": "Primary tenant B",
                    "organization_type": "Startup",
                },
                headers=headers_adm,
            )
            assert res_b.status_code == 201, res_b.text
            org_b = res_b.json()
            created_tenant_ids.append(org_b["tenant_id"])
            assert re.match(r"^O\d{3,}$", org_b["organization_id"]), org_b["organization_id"]
            assert re.match(r"^T\d{3,}$", org_b["tenant_id"]), org_b["tenant_id"]
            assert org_b["organization_id"] != org_a["organization_id"]
            assert org_b["tenant_id"] != org_a["tenant_id"]

            # Assign User A as owner of Org A and User B as owner of Org B via Admin API
            assert (
                client.post(
                    f"/api/admin/organizations/{org_a['organization_id']}/members",
                    json={"user_id": user_a["id"], "role": "owner"},
                    headers=headers_adm,
                ).status_code
                == 201
            )
            assert (
                client.post(
                    f"/api/admin/organizations/{org_b['organization_id']}/members",
                    json={"user_id": user_b["id"], "role": "owner"},
                    headers=headers_adm,
                ).status_code
                == 201
            )

            # List isolation
            list_a = client.get("/api/organizations", headers=headers_a).json()
            list_b = client.get("/api/organizations", headers=headers_b).json()
            assert [o["organization_id"] for o in list_a] == [org_a["organization_id"]]
            assert [o["organization_id"] for o in list_b] == [org_b["organization_id"]]

            # Cross-tenant isolation: A cannot access B, B cannot access A
            assert client.get(f"/api/organizations/{org_a['organization_id']}", headers=headers_a).status_code == 200
            assert client.get(f"/api/organizations/{org_b['organization_id']}", headers=headers_b).status_code == 200
            assert client.get(f"/api/organizations/{org_b['organization_id']}", headers=headers_a).status_code == 403
            assert client.get(f"/api/organizations/{org_a['organization_id']}", headers=headers_b).status_code == 403
            assert client.get(f"/api/organizations/{org_b['organization_id']}/members", headers=headers_a).status_code == 403
            assert client.get(f"/api/organizations/{org_a['organization_id']}/members", headers=headers_b).status_code == 403
            assert (
                client.patch(
                    f"/api/organizations/{org_b['organization_id']}",
                    json={"description": "Hacked"},
                    headers=headers_a,
                ).status_code
                == 403
            )

            # Role enforcement: add User B as 'member' of Organization A
            db = SessionLocal()
            try:
                db.add(
                    Membership(
                        tenant_id=org_a["tenant_id"],
                        user_id=user_b["id"],
                        role="member",
                        status="active",
                    )
                )
                db.commit()
            finally:
                db.close()

            # Member User B can read Org A and its members, but cannot PATCH owner settings
            assert client.get(f"/api/organizations/{org_a['organization_id']}", headers=headers_b).status_code == 200
            members_res = client.get(f"/api/organizations/{org_a['organization_id']}/members", headers=headers_b)
            assert members_res.status_code == 200
            assert len(members_res.json()) == 3
            assert (
                client.patch(
                    f"/api/organizations/{org_a['organization_id']}",
                    json={"description": "Unauthorized edit"},
                    headers=headers_b,
                ).status_code
                == 403
            )

            # Owner User A can PATCH Org A
            patch_res = client.patch(
                f"/api/organizations/{org_a['organization_id']}",
                json={"description": "Updated by owner"},
                headers=headers_a,
            )
            assert patch_res.status_code == 200, patch_res.text
            assert patch_res.json()["description"] == "Updated by owner"

            # Verify audit_log entries exist for org A
            db = SessionLocal()
            try:
                actions = {
                    row[0]
                    for row in db.query(AuditLog.action)
                    .filter(AuditLog.tenant_id == org_a["tenant_id"])
                    .all()
                }
                assert {"organization.created", "membership.created", "organization.updated"} <= actions
            finally:
                db.close()
    finally:
        _cleanup(
            created_tenant_ids,
            [user_a["firebase_uid"], user_b["firebase_uid"], admin_u["firebase_uid"]],
        )


def test_concurrent_organization_creation_generates_unique_o_and_t_ids():
    admin_u = _create_verified_user("conc_org_adm")
    created_tenant_ids: list[str] = []

    db = SessionLocal()
    try:
        db.add(PlatformAdmin(user_id=admin_u["id"], role="super_admin"))
        db.commit()
    finally:
        db.close()

    def fake_verify(token: str) -> dict:
        uid = token.removeprefix("token-")
        return {
            "uid": uid,
            "email": f"{uid}@example.com",
            "email_verified": True,
            "name": f"Concurrent {uid[-4:]}",
        }

    def create_one(idx: int) -> dict:
        res = client.post(
            "/api/organizations",
            json={"name": f"Concurrent Org {idx} {uuid.uuid4().hex[:6]}"},
            headers={"Authorization": f"Bearer token-{admin_u['firebase_uid']}"},
        )
        assert res.status_code == 201, res.text
        return res.json()

    try:
        with patch("app.core.security.verify_firebase_id_token", side_effect=fake_verify):
            with ThreadPoolExecutor(max_workers=4) as pool:
                results = list(pool.map(create_one, range(4)))

        org_ids = [r["organization_id"] for r in results]
        tenant_ids = [r["tenant_id"] for r in results]
        created_tenant_ids.extend(tenant_ids)

        assert len(set(org_ids)) == 4, f"Duplicate org IDs: {org_ids}"
        assert len(set(tenant_ids)) == 4, f"Duplicate tenant IDs: {tenant_ids}"
        for oid, tid in zip(org_ids, tenant_ids):
            assert re.match(r"^O\d{3,}$", oid), oid
            assert re.match(r"^T\d{3,}$", tid), tid
    finally:
        _cleanup(created_tenant_ids, [admin_u["firebase_uid"]])


if __name__ == "__main__":
    test_organization_foundation_and_tenant_isolation()
    test_concurrent_organization_creation_generates_unique_o_and_t_ids()
    print("ALL_ORGANIZATION_TESTS_PASSED")

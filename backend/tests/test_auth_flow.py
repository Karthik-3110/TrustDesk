import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi.testclient import TestClient
from firebase_admin import auth as firebase_auth
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.core.firebase import FirebaseConfigError, get_firebase_app
from app.db.database import SessionLocal, get_db
from app.db.models import User
from app.main import app

client = TestClient(app)


def _cleanup_test_user(*firebase_uids: str) -> None:
    db = SessionLocal()
    try:
        if firebase_uids:
            db.query(User).filter(User.firebase_uid.in_(firebase_uids)).delete(
                synchronize_session=False
            )
            db.commit()
        db.execute(
            text(
                """
                SELECT setval(
                    'user_code_seq',
                    GREATEST(
                        COALESCE(
                            (SELECT MAX(SUBSTRING(id FROM 2)::bigint)
                             FROM users
                             WHERE id ~ '^U[0-9]+$'),
                            0
                        ),
                        1
                    ),
                    EXISTS (SELECT 1 FROM users)
                );
                """
            )
        )
        db.commit()
    finally:
        db.close()


def test_google_registration_and_existing_user_login_and_me():
    test_uid = f"test_google_{uuid.uuid4().hex[:12]}"
    test_email = f"{test_uid}@example.com"

    claims = {
        "uid": test_uid,
        "email": test_email,
        "email_verified": True,
        "name": "Google Test User",
    }

    try:
        # Test A: First-time Google registration -> creates 1 row in PostgreSQL
        with patch("app.core.security.verify_firebase_id_token", return_value=claims):
            res1 = client.post(
                "/api/auth/session",
                headers={"Authorization": "Bearer valid-google-token"},
            )
            assert res1.status_code == 200, res1.text
            data1 = res1.json()
            assert data1["firebase_uid"] == test_uid
            assert re.match(r"^U\d{3,}$", data1["id"]), data1["id"]
            assert data1["id"] != test_uid
            assert data1["email"] == test_email
            assert data1["full_name"] == "Google Test User"
            assert data1["email_verified"] is True
            assert data1["is_active"] is True

            # Test C: Existing user login -> returns same user ID, no duplicate
            res2 = client.post(
                "/api/auth/session",
                headers={"Authorization": "Bearer valid-google-token"},
            )
            assert res2.status_code == 200, res2.text
            data2 = res2.json()
            assert data2["id"] == data1["id"]

            # GET /api/auth/me returns synchronized profile
            me_res = client.get(
                "/api/auth/me",
                headers={"Authorization": "Bearer valid-google-token"},
            )
            assert me_res.status_code == 200, me_res.text
            assert me_res.json()["id"] == data1["id"]

        # Verify exactly 1 row in PostgreSQL
        db = SessionLocal()
        try:
            count = db.query(User).filter(User.firebase_uid == test_uid).count()
            assert count == 1
        finally:
            db.close()

        # Test D: Without token (after logout), /api/auth/me is 401 while DB row remains
        unauth_res = client.get("/api/auth/me")
        assert unauth_res.status_code == 401

        db = SessionLocal()
        try:
            still_exists = db.query(User).filter(User.firebase_uid == test_uid).first()
            assert still_exists is not None
        finally:
            db.close()
    finally:
        _cleanup_test_user(test_uid)


def test_unverified_email_blocked_until_verified():
    test_uid = f"test_email_{uuid.uuid4().hex[:12]}"
    test_email = f"{test_uid}@example.com"

    unverified_claims = {
        "uid": test_uid,
        "email": test_email,
        "email_verified": False,
        "name": "Unverified User",
    }
    verified_claims = {
        **unverified_claims,
        "email_verified": True,
    }

    try:
        # Test B & E: Unverified email cannot establish session or access /me
        with patch(
            "app.core.security.verify_firebase_id_token",
            return_value=unverified_claims,
        ):
            res_session = client.post(
                "/api/auth/session",
                headers={"Authorization": "Bearer unverified-token"},
            )
            assert res_session.status_code == 403

            res_me = client.get(
                "/api/auth/me",
                headers={"Authorization": "Bearer unverified-token"},
            )
            assert res_me.status_code == 403

        # Ensure no row was created while unverified
        db = SessionLocal()
        try:
            assert db.query(User).filter(User.firebase_uid == test_uid).first() is None
        finally:
            db.close()

        # Once verified, session sync succeeds
        with patch(
            "app.core.security.verify_firebase_id_token",
            return_value=verified_claims,
        ):
            res_ok = client.post(
                "/api/auth/session",
                headers={"Authorization": "Bearer verified-token"},
            )
            assert res_ok.status_code == 200
            assert res_ok.json()["email_verified"] is True
    finally:
        _cleanup_test_user(test_uid)


def test_invalid_and_expired_tokens_return_401():
    # Missing header
    assert client.post("/api/auth/session").status_code == 401
    assert client.get("/api/auth/me").status_code == 401

    # Invalid token
    with patch(
        "app.core.security.verify_firebase_id_token",
        side_effect=firebase_auth.InvalidIdTokenError("invalid"),
    ):
        res = client.post(
            "/api/auth/session",
            headers={"Authorization": "Bearer bad-token"},
        )
        assert res.status_code == 401

    # Expired token
    with patch(
        "app.core.security.verify_firebase_id_token",
        side_effect=firebase_auth.ExpiredIdTokenError("expired", cause=None),
    ):
        res = client.get(
            "/api/auth/me",
            headers={"Authorization": "Bearer expired-token"},
        )
        assert res.status_code == 401


def test_database_failure_returns_503():
    class BrokenSession:
        def query(self, *args, **kwargs):
            raise OperationalError("SELECT 1", {}, Exception("DB down"))

    def override_broken_db():
        yield BrokenSession()

    claims = {
        "uid": "db_fail_uid",
        "email": "dbfail@example.com",
        "email_verified": True,
        "name": "DB Fail User",
    }

    app.dependency_overrides[get_db] = override_broken_db
    try:
        with patch("app.core.security.verify_firebase_id_token", return_value=claims):
            res = client.post(
                "/api/auth/session",
                headers={"Authorization": "Bearer valid-token"},
            )
            assert res.status_code == 503
    finally:
        app.dependency_overrides.clear()


def test_cors_allows_localhost_5173():
    res = client.options(
        "/api/auth/session",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert res.status_code == 200
    assert res.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_firebase_admin_initializes_from_backend_env():
    fb_app = get_firebase_app()
    assert fb_app is not None
    assert fb_app.project_id == "trustdesk-67198"


def test_missing_service_account_returns_503():
    with patch(
        "app.core.security.verify_firebase_id_token",
        side_effect=FirebaseConfigError("Firebase Admin credentials are not configured."),
    ):
        res = client.post(
            "/api/auth/session",
            headers={"Authorization": "Bearer any-token"},
        )
        assert res.status_code == 503


def test_project_mismatch_returns_401():
    with patch(
        "app.core.security.verify_firebase_id_token",
        side_effect=firebase_auth.InvalidIdTokenError(
            'Firebase ID token has incorrect "aud" (audience) claim.'
        ),
    ):
        res = client.post(
            "/api/auth/session",
            headers={"Authorization": "Bearer wrong-project-token"},
        )
        assert res.status_code == 401
        assert "project" in res.json()["detail"].lower()


def test_concurrent_user_registrations_get_unique_sequential_codes():
    uids = [f"test_conc_{i}_{uuid.uuid4().hex[:8]}" for i in range(4)]

    def fake_verify(token: str) -> dict:
        uid = token.removeprefix("token-")
        return {
            "uid": uid,
            "email": f"{uid}@example.com",
            "email_verified": True,
            "name": f"Concurrent User {uid[-4:]}",
        }

    def register_one(uid: str) -> dict:
        res = client.post(
            "/api/auth/session",
            headers={"Authorization": f"Bearer token-{uid}"},
        )
        assert res.status_code == 200, res.text
        return res.json()

    try:
        with patch(
            "app.core.security.verify_firebase_id_token",
            side_effect=fake_verify,
        ):
            with ThreadPoolExecutor(max_workers=4) as pool:
                results = list(pool.map(register_one, uids))

        codes = sorted(r["id"] for r in results)
        assert len(set(codes)) == 4, f"Duplicate IDs generated: {codes}"
        for code in codes:
            assert re.match(r"^U\d{3,}$", code), code
    finally:
        _cleanup_test_user(*uids)


def test_get_me_returns_404_when_user_not_synced_and_patch_updates_name():
    unsynced_uid = f"test_unsynced_{uuid.uuid4().hex[:12]}"
    unsynced_claims = {
        "uid": unsynced_uid,
        "email": f"{unsynced_uid}@example.com",
        "email_verified": True,
        "name": "Unsynced User",
        "picture": "https://example.com/avatar.png",
        "firebase": {"sign_in_provider": "google.com"},
    }

    try:
        with patch(
            "app.core.security.verify_firebase_id_token",
            return_value=unsynced_claims,
        ):
            # GET /api/auth/me before /session must return 404
            res_404 = client.get(
                "/api/auth/me",
                headers={"Authorization": "Bearer valid-unsynced"},
            )
            assert res_404.status_code == 404, res_404.text

            # Sync via POST /api/auth/session
            res_sync = client.post(
                "/api/auth/session",
                headers={"Authorization": "Bearer valid-unsynced"},
            )
            assert res_sync.status_code == 200, res_sync.text
            synced = res_sync.json()
            assert synced["profile_picture"] == "https://example.com/avatar.png"
            assert synced["auth_provider"] == "google.com"

            # PATCH /api/auth/me updates full_name only
            res_patch = client.patch(
                "/api/auth/me",
                json={"full_name": "Updated Name"},
                headers={"Authorization": "Bearer valid-unsynced"},
            )
            assert res_patch.status_code == 200, res_patch.text
            assert res_patch.json()["full_name"] == "Updated Name"
            assert res_patch.json()["id"] == synced["id"]

            # Empty full_name rejected with 422
            res_bad = client.patch(
                "/api/auth/me",
                json={"full_name": "   "},
                headers={"Authorization": "Bearer valid-unsynced"},
            )
            assert res_bad.status_code == 422
    finally:
        _cleanup_test_user(unsynced_uid)


if __name__ == "__main__":
    test_firebase_admin_initializes_from_backend_env()
    test_google_registration_and_existing_user_login_and_me()
    test_unverified_email_blocked_until_verified()
    test_invalid_and_expired_tokens_return_401()
    test_missing_service_account_returns_503()
    test_project_mismatch_returns_401()
    test_database_failure_returns_503()
    test_cors_allows_localhost_5173()
    test_concurrent_user_registrations_get_unique_sequential_codes()
    test_get_me_returns_404_when_user_not_synced_and_patch_updates_name()
    print("ALL_AUTH_TESTS_PASSED")

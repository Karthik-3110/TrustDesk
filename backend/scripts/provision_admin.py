"""Run from backend with python -m scripts.provision_admin in a trusted setup session."""

from getpass import getpass
from firebase_admin import auth
from app.core.firebase import get_firebase_app
from app.core.config import settings


def main():
    if settings.superadmin_firebase_uid:
        raise SystemExit("An administrator UID is already configured. Use Firebase password reset.")
    email = input("New administrator email: ").strip()
    password = getpass("Initial password (at least 16 characters): ")
    if len(password) < 16 or password != getpass("Repeat password: "):
        raise SystemExit("Passwords must match and contain at least 16 characters.")
    try:
        user = auth.create_user(
            email=email,
            password=password,
            email_verified=False,
            display_name="TrustDesk administrator",
            app=get_firebase_app(),
        )
    except auth.EmailAlreadyExistsError:
        raise SystemExit("Email already registered. Refusing to promote an existing account.") from None
    print("Store this UID in the backend secret manager as TRUSTDESK_SUPERADMIN_FIREBASE_UID:", user.uid)
    print("Sign in, send verification and verify the mailbox before accessing the dashboard.")


if __name__ == "__main__":
    main()

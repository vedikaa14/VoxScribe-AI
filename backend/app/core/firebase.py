import firebase_admin
from firebase_admin import auth, credentials

from app.core.config import settings


def get_firebase_app() -> firebase_admin.App:
    """Return the existing Firebase app or initialize it using ADC."""
    try:
        return firebase_admin.get_app()
    except ValueError:
        credential = credentials.ApplicationDefault()

        return firebase_admin.initialize_app(
            credential=credential,
            options={
                "projectId": settings.gcp_project_id,
            },
        )


def verify_firebase_token(id_token: str) -> dict:
    """Verify a Firebase ID token and return its decoded claims."""
    if not id_token or not id_token.strip():
        raise ValueError("Firebase ID token cannot be empty.")

    app = get_firebase_app()

    return auth.verify_id_token(
        id_token,
        app=app,
        check_revoked=True,
    )
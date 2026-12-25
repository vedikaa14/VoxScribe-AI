from fastapi import APIRouter, Depends

from app.core.security import get_current_user
from app.db.models.user import User


router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.get("/me")
def get_my_profile(
    current_user: User = Depends(get_current_user),
):
    """Return the currently authenticated user's profile."""

    return {
        "id": current_user.id,
        "firebase_uid": current_user.firebase_uid,
        "email": current_user.email,
        "created_at": current_user.created_at,
    }
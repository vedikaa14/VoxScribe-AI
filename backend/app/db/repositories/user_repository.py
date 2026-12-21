from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models.user import User


def create_user(db: Session, firebase_uid: str, email: str) -> User:
    """Create and return a user, rolling back if the database rejects it."""
    user = User(firebase_uid=firebase_uid, email=email)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise

    db.refresh(user)
    return user


def get_user_by_firebase_uid(
    db: Session,
    firebase_uid: str,
) -> User | None:
    """Return the user with the given Firebase UID, or None if no match exists."""
    statement = select(User).where(User.firebase_uid == firebase_uid)
    return db.scalar(statement)

from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError

from app.db.models.user import User
from app.db.repositories.user_repository import (
    create_user,
    get_user_by_firebase_uid,
)
from app.db.session import SessionLocal


TEST_FIREBASE_UID = "test_firebase_001"
TEST_FIREBASE_UID_DUPLICATE = "test_firebase_duplicate_001"
TEST_EMAIL = "test_voxscribe@example.com"


def cleanup_test_users(db) -> None:
    """Remove test users created by this script."""
    db.rollback()
    db.execute(
        delete(User).where(
            User.email == TEST_EMAIL,
            User.firebase_uid.in_(
                [TEST_FIREBASE_UID, TEST_FIREBASE_UID_DUPLICATE]
            ),
        )
    )
    db.commit()


def main() -> None:
    db = SessionLocal()

    try:
        cleanup_test_users(db)
        print("PASS cleanup: no previous test users remain")

        try:
            created_user = create_user(
                db,
                firebase_uid=TEST_FIREBASE_UID,
                email=TEST_EMAIL,
            )
            if (
                created_user.firebase_uid == TEST_FIREBASE_UID
                and created_user.email == TEST_EMAIL
            ):
                print("PASS create_user: user created with expected details")
            else:
                print("FAIL create_user: returned user details are incorrect")
                return
        except Exception as error:
            print(f"FAIL create_user: unexpected error: {type(error).__name__}")
            return

        try:
            retrieved_user = get_user_by_firebase_uid(
                db,
                TEST_FIREBASE_UID,
            )
            if (
                retrieved_user is not None
                and retrieved_user.firebase_uid == TEST_FIREBASE_UID
                and retrieved_user.email == TEST_EMAIL
            ):
                print("PASS get_user_by_firebase_uid: user retrieved correctly")
            else:
                print("FAIL get_user_by_firebase_uid: user was not found")
        except Exception as error:
            print(
                "FAIL get_user_by_firebase_uid: "
                f"unexpected error: {type(error).__name__}"
            )

        try:
            create_user(
                db,
                firebase_uid=TEST_FIREBASE_UID_DUPLICATE,
                email=TEST_EMAIL,
            )
            print("FAIL duplicate email: IntegrityError was not raised")
        except IntegrityError:
            print("PASS duplicate email: IntegrityError was caught")

            try:
                usable_user = get_user_by_firebase_uid(
                    db,
                    TEST_FIREBASE_UID,
                )
                if usable_user is not None:
                    print("PASS rollback: session remains usable")
                else:
                    print("FAIL rollback: original user could not be queried")
            except Exception as error:
                print(
                    "FAIL rollback: session query failed "
                    f"with {type(error).__name__}"
                )
    finally:
        try:
            cleanup_test_users(db)
            print("PASS cleanup: test users removed")
        except Exception as error:
            print(f"FAIL cleanup: unexpected error: {type(error).__name__}")
        finally:
            db.close()
            print("PASS session: database session closed")


if __name__ == "__main__":
    main()

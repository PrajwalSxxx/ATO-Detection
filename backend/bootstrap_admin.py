"""Promote a verified account during the first production deployment."""
import argparse
from app.database.session import SessionLocal
from app.models.user import User
from app.services.audit_service import write_audit_log


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("user_id", help="Verified account UUID from the registration response")
    user_id = parser.parse_args().user_id
    with SessionLocal.begin() as db:
        if db.query(User).filter_by(role="admin").first():
            raise SystemExit("An administrator already exists")
        user = db.get(User, user_id)
        if not user or not user.is_active or user.is_locked or not user.phone_verified:
            raise SystemExit("A verified, active account is required")
        user.role = "admin"
        user.active_session_id = "revoked"
        write_audit_log(db, "INITIAL_ADMIN_PROVISIONED", user_id=user.id)


if __name__ == "__main__":
    main()

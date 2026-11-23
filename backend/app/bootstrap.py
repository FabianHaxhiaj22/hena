"""Create the first admin account from environment variables.

Runs on startup and via ``python -m app.bootstrap``. It only acts when the
users table is empty, so the env password stops mattering once the platform is
set up. The admin is required to change it at first login. The password is
never logged.
"""

import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import session_factory
from app.models import AuditEvent, Role, User
from app.security import USERNAME_RE, hash_password, password_problem

log = logging.getLogger("hena.bootstrap")


def ensure_first_admin(db: Session) -> bool:
    if (db.scalar(select(func.count()).select_from(User)) or 0) > 0:
        return False
    s = get_settings()
    if not s.admin_username or not s.admin_password:
        log.warning(
            "No users exist and HENA_ADMIN_USERNAME/HENA_ADMIN_PASSWORD are not set; "
            "nobody can log in until they are."
        )
        return False
    username = s.admin_username.strip().lower()
    password = s.admin_password.get_secret_value()
    if not USERNAME_RE.fullmatch(username):
        raise ValueError("HENA_ADMIN_USERNAME is not a valid username (no emails).")
    if problem := password_problem(password, username):
        raise ValueError(f"HENA_ADMIN_PASSWORD rejected: {problem}")

    user = User(
        username=username,
        display_name="Administrator",
        role=Role.admin,
        password_hash=hash_password(password),
        must_change_password=True,
    )
    db.add(user)
    db.flush()
    db.add(AuditEvent(actor_id=None, action="admin_bootstrapped", target_user_id=user.id))
    db.commit()
    log.info("First admin account '%s' created from environment.", username)
    return True


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    with session_factory()() as db:
        ensure_first_admin(db)


if __name__ == "__main__":
    main()

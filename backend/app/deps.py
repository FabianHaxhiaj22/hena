from collections.abc import Callable

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import Role, User
from app.security import decode_session_token

NOT_AUTHENTICATED = "Duhet të hyni në llogari."
FORBIDDEN = "Nuk keni leje për këtë veprim."


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(get_settings().session_cookie_name)
    decoded = decode_session_token(token) if token else None
    if decoded is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, NOT_AUTHENTICATED)
    user_id, version = decoded
    user = db.get(User, user_id)
    if user is None or not user.is_active or user.token_version != version:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, NOT_AUTHENTICATED)
    return user


def get_active_user(user: User = Depends(get_current_user)) -> User:
    """A logged-in user who has already replaced their one-time password."""
    if user.must_change_password:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Duhet të ndryshoni fjalëkalimin fillestar.")
    return user


def require_roles(*roles: Role) -> Callable[..., User]:
    def checker(user: User = Depends(get_active_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, FORBIDDEN)
        return user

    return checker


require_admin = require_roles(Role.admin)
require_analyst = require_roles(Role.admin, Role.analyst)

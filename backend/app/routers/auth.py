from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import get_current_user
from app.models import AuditEvent, User
from app.schemas import ChangePasswordIn, LoginIn, MessageOut, UserOut
from app.security import (
    client_key,
    client_throttle,
    create_session_token,
    hash_password,
    login_throttle,
    password_problem,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

BAD_CREDENTIALS = "Emri i përdoruesit ose fjalëkalimi është i gabuar."
# Constant-time-ish dummy verification for unknown users.
_DUMMY_HASH = hash_password("hena-dummy-password-for-timing")


def _set_session(response: Response, user: User) -> None:
    s = get_settings()
    response.set_cookie(
        s.session_cookie_name,
        create_session_token(user.id, user.token_version),
        max_age=s.session_hours * 3600,
        httponly=True,
        secure=s.cookie_secure,
        samesite="strict",
        path="/",
    )


@router.post("/login", response_model=UserOut)
def login(
    body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)
) -> User:
    key = body.username.strip().lower()
    client = client_key(
        request.headers.get("x-forwarded-for"), request.client.host if request.client else None
    )
    if login_throttle.is_locked(key) or client_throttle.is_locked(client):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Shumë përpjekje të dështuara. Provoni përsëri pas disa minutash.",
        )
    user = db.scalar(select(User).where(User.username == key))
    ok = verify_password(user.password_hash if user else _DUMMY_HASH, body.password)
    if not user or not ok or not user.is_active:
        login_throttle.record_failure(key)
        client_throttle.record_failure(client)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, BAD_CREDENTIALS)

    login_throttle.reset(key)
    user.last_login_at = datetime.now(UTC)
    db.commit()
    _set_session(response, user)
    return user


@router.post("/logout", response_model=MessageOut)
def logout(response: Response) -> MessageOut:
    response.delete_cookie(get_settings().session_cookie_name, path="/")
    return MessageOut(detail="Dolët nga llogaria.")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> User:
    return user


@router.post("/tour-seen", response_model=UserOut)
def tour_seen(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    """Remember that this user finished or skipped the walkthrough (first time only)."""
    if user.tour_seen_at is None:
        user.tour_seen_at = datetime.now(UTC)
        db.commit()
    return user


@router.post("/change-password", response_model=UserOut)
def change_password(
    body: ChangePasswordIn,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    if not verify_password(user.password_hash, body.current_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Fjalëkalimi aktual është i gabuar.")
    if body.new_password == body.current_password:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Fjalëkalimi i ri duhet të jetë i ndryshëm."
        )
    problem = password_problem(body.new_password, user.username)
    if problem:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, problem)

    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.token_version += 1  # log out other sessions
    db.add(AuditEvent(actor_id=user.id, action="password_changed", target_user_id=user.id))
    db.commit()
    _set_session(response, user)
    return user

"""Invite-only account management (admin only).

Generated passwords are returned exactly once in the response body, are never
stored in plain text (only the Argon2 hash) and are never logged.
"""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import require_admin
from app.models import AuditEvent, Role, User
from app.schemas import OneTimeCredentials, UserCreateIn, UserOut, UserUpdateIn
from app.security import USERNAME_RE, generate_password, hash_password

router = APIRouter(prefix="/api/users", tags=["users"])


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"


def _get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Përdoruesi nuk u gjet.")
    return user


def _active_admins(db: Session) -> int:
    return (
        db.scalar(
            select(func.count()).select_from(User).where(User.role == Role.admin, User.is_active)
        )
        or 0
    )


@router.get("", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), _: User = Depends(require_admin)) -> list[User]:
    return list(db.scalars(select(User).order_by(User.created_at, User.id)))


@router.post("", response_model=OneTimeCredentials, status_code=status.HTTP_201_CREATED)
def create_user(
    body: UserCreateIn,
    response: Response,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> OneTimeCredentials:
    username = body.username.strip().lower()
    if not USERNAME_RE.fullmatch(username):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Emri i përdoruesit: 3–32 karaktere, vetëm shkronja të vogla, shifra, '.', '_' "
            "ose '-'. Mos përdorni adresë emaili.",
        )
    if db.scalar(select(User).where(User.username == username)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Ky emër përdoruesi ekziston tashmë.")

    password = generate_password()
    user = User(
        username=username,
        display_name=(body.display_name or "").strip() or None,
        role=body.role,
        password_hash=hash_password(password),
        must_change_password=True,
        created_by_id=admin.id,
    )
    db.add(user)
    db.flush()
    db.add(
        AuditEvent(
            actor_id=admin.id,
            action="user_created",
            target_user_id=user.id,
            details={"role": body.role.value},
        )
    )
    db.commit()
    _no_store(response)
    return OneTimeCredentials(
        user=UserOut.model_validate(user), username=username, password=password
    )


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    body: UserUpdateIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> User:
    user = _get_user(db, user_id)
    changes: dict[str, object] = {}

    demoting = body.role is not None and body.role != Role.admin and user.role == Role.admin
    deactivating = body.is_active is False and user.is_active and user.role == Role.admin
    if (demoting or deactivating) and _active_admins(db) <= 1:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Duhet të mbetet të paktën një administrator aktiv."
        )
    if user.id == admin.id and body.is_active is False:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Nuk mund të çaktivizoni veten.")

    if body.display_name is not None:
        user.display_name = body.display_name.strip() or None
        changes["display_name"] = True
    if body.role is not None and body.role != user.role:
        user.role = body.role
        user.token_version += 1
        changes["role"] = body.role.value
    if body.is_active is not None and body.is_active != user.is_active:
        user.is_active = body.is_active
        user.token_version += 1
        changes["is_active"] = body.is_active

    if changes:
        db.add(
            AuditEvent(
                actor_id=admin.id, action="user_updated", target_user_id=user.id, details=changes
            )
        )
    db.commit()
    return user


@router.post("/{user_id}/reset-password", response_model=OneTimeCredentials)
def reset_password(
    user_id: int,
    response: Response,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> OneTimeCredentials:
    user = _get_user(db, user_id)
    password = generate_password()
    user.password_hash = hash_password(password)
    user.must_change_password = True
    user.token_version += 1
    db.add(AuditEvent(actor_id=admin.id, action="password_reset", target_user_id=user.id))
    db.commit()
    _no_store(response)
    return OneTimeCredentials(
        user=UserOut.model_validate(user), username=user.username, password=password
    )

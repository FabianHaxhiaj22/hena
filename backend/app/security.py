"""Password hashing, generated passwords, session tokens and login throttling."""

import re
import secrets
import threading
import time
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.config import get_settings

_hasher = PasswordHasher()

# No ambiguous characters (0/O, 1/l/I) so a password read off the screen is easy to type.
_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,31}$")
MIN_PASSWORD_LENGTH = 12


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def generate_password(groups: int = 4, group_len: int = 4) -> str:
    """e.g. ``Xk7p-3MwQ-tR9z-H2fa`` (~22 bits per group, ~90 bits total)."""
    return "-".join(
        "".join(secrets.choice(_ALPHABET) for _ in range(group_len)) for _ in range(groups)
    )


def password_problem(password: str, username: str) -> str | None:
    """Return an Albanian error message if the password is too weak, else None."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Fjalëkalimi duhet të ketë të paktën {MIN_PASSWORD_LENGTH} karaktere."
    if username and username.lower() in password.lower():
        return "Fjalëkalimi nuk duhet të përmbajë emrin e përdoruesit."
    if len(set(password)) < 5:
        return "Fjalëkalimi është shumë i thjeshtë."
    return None


# ------------------------------------------------------------------- sessions

_ALGO = "HS256"


def create_session_token(user_id: int, token_version: int) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "ver": token_version,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=s.session_hours)).timestamp()),
    }
    return jwt.encode(payload, s.secret_key.get_secret_value(), algorithm=_ALGO)


def decode_session_token(token: str) -> tuple[int, int] | None:
    try:
        payload = jwt.decode(
            token,
            get_settings().secret_key.get_secret_value(),
            algorithms=[_ALGO],
            options={"require": ["sub", "exp", "ver"]},
        )
        return int(payload["sub"]), int(payload["ver"])
    except (jwt.PyJWTError, ValueError, KeyError):
        return None


# ------------------------------------------------------------- login throttle


class LoginThrottle:
    """In-memory lockout after repeated failures (per username)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._failures: dict[str, list[float]] = {}

    def _window(self) -> int:
        return get_settings().login_lockout_seconds

    def is_locked(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            recent = [t for t in self._failures.get(key, []) if now - t < self._window()]
            self._failures[key] = recent
            return len(recent) >= get_settings().login_max_failures

    def record_failure(self, key: str) -> None:
        with self._lock:
            self._failures.setdefault(key, []).append(time.monotonic())

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._failures.clear()
            else:
                self._failures.pop(key, None)


login_throttle = LoginThrottle()

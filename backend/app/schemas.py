from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models import Role


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    display_name: str | None
    role: Role
    is_active: bool
    must_change_password: bool
    created_at: datetime
    last_login_at: datetime | None
    tour_seen_at: datetime | None = None


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


class UserCreateIn(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    display_name: str | None = Field(default=None, max_length=80)
    role: Role


class UserUpdateIn(BaseModel):
    display_name: str | None = Field(default=None, max_length=80)
    role: Role | None = None
    is_active: bool | None = None


class OneTimeCredentials(BaseModel):
    """Returned exactly once, when an account is created or its password reset."""

    user: UserOut
    username: str
    password: str


class MessageOut(BaseModel):
    detail: str

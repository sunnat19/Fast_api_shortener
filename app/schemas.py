import uuid
from datetime import datetime

from pydantic import BaseModel, Field, HttpUrl


# ──────────────────── Auth ────────────────────
class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=6)


class UserResponse(BaseModel):
    id: uuid.UUID
    username: str
    created_at: datetime

    model_config = {"from_attributes": True}


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ──────────────────── Links ────────────────────
class LinkCreate(BaseModel):
    original_url: HttpUrl
    custom_alias: str | None = Field(
        None, min_length=3, max_length=20, pattern=r"^[a-zA-Z0-9_-]+$"
    )
    expires_at: datetime | None = None


class LinkUpdate(BaseModel):
    original_url: HttpUrl


class LinkResponse(BaseModel):
    id: uuid.UUID
    short_code: str
    original_url: str
    created_at: datetime
    expires_at: datetime | None = None
    is_active: bool

    model_config = {"from_attributes": True}


class LinkStats(BaseModel):
    short_code: str
    original_url: str
    created_at: datetime
    access_count: int
    last_accessed_at: datetime | None = None

    model_config = {"from_attributes": True}


class CleanupRequest(BaseModel):
    days: int = Field(30, ge=1, description="Delete links unused for this many days")

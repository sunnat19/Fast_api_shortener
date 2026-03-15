"""Unit tests for app.auth — password hashing and JWT tokens."""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from jose import jwt

from app.auth import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.config import settings


# ─── Password hashing ─────────────────────────────────
class TestPasswordHashing:
    def test_hash_password_returns_string(self):
        h = hash_password("secret")
        assert isinstance(h, str)
        assert h != "secret"

    def test_verify_password_correct(self):
        h = hash_password("mypassword")
        assert verify_password("mypassword", h) is True

    def test_verify_password_wrong(self):
        h = hash_password("mypassword")
        assert verify_password("wrong", h) is False

    def test_hash_password_different_each_time(self):
        h1 = hash_password("same")
        h2 = hash_password("same")
        assert h1 != h2  # bcrypt salt differs


# ─── JWT tokens ────────────────────────────────────────
class TestJWT:
    def test_create_access_token_returns_string(self):
        token = create_access_token({"sub": "user-id-123"})
        assert isinstance(token, str)

    def test_create_access_token_contains_sub(self):
        token = create_access_token({"sub": "user-id-123"})
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )
        assert payload["sub"] == "user-id-123"

    def test_create_access_token_contains_exp(self):
        token = create_access_token({"sub": "x"})
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )
        assert "exp" in payload

    def test_decode_access_token_valid(self):
        token = create_access_token({"sub": "abc"})
        payload = decode_access_token(token)
        assert payload is not None
        assert payload["sub"] == "abc"

    def test_decode_access_token_expired(self):
        # Create token that already expired
        data = {
            "sub": "abc",
            "exp": datetime.now(timezone.utc) - timedelta(seconds=10),
        }
        token = jwt.encode(data, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
        assert decode_access_token(token) is None

    def test_decode_access_token_invalid_signature(self):
        token = create_access_token({"sub": "abc"})
        # Tamper the token
        parts = token.split(".")
        parts[2] = parts[2][::-1]  # reverse signature
        tampered = ".".join(parts)
        assert decode_access_token(tampered) is None

    def test_decode_access_token_garbage(self):
        assert decode_access_token("not.a.jwt") is None
        assert decode_access_token("") is None

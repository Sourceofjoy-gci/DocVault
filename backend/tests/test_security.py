"""Security utilities tests."""

import pytest
from datetime import timedelta

from app.core.security import (
    create_access_token,
    decode_access_token,
    create_refresh_token,
    hash_password,
    verify_password,
)


def test_hash_password_returns_different_string():
    plain = "supersecret"
    hashed = hash_password(plain)
    assert hashed != plain
    assert hashed.startswith("$2b$")


def test_verify_password_correct():
    plain = "supersecret"
    hashed = hash_password(plain)
    assert verify_password(plain, hashed) is True


def test_verify_password_wrong():
    plain = "supersecret"
    hashed = hash_password(plain)
    assert verify_password("wrongpassword", hashed) is False


def test_create_access_token():
    token = create_access_token(data={"sub": "user-123"})
    assert isinstance(token, str)
    assert len(token) > 0


def test_decode_access_token_valid():
    token = create_access_token(data={"sub": "user-123"})
    payload = decode_access_token(token)
    assert payload is not None
    assert payload["sub"] == "user-123"
    assert payload["type"] == "access"


def test_decode_access_token_invalid():
    result = decode_access_token("not.a.valid.token")
    assert result is None


def test_create_refresh_token():
    token = create_refresh_token(data={"sub": "user-123"})
    assert isinstance(token, str)
    assert len(token) > 0
    payload = decode_access_token(token)
    assert payload is not None
    assert payload["type"] == "refresh"
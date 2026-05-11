"""Security utilities tests."""

import pytest
from app.core.security import hash_password, verify_password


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
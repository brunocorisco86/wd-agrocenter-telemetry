from __future__ import annotations

from wikidados.auth import (
    create_session_token,
    has_min_role,
    hash_password,
    verify_password,
    verify_session_token,
)


def test_password_hash_and_verify() -> None:
    hashed = hash_password("SenhaForte123")
    assert ":" in hashed
    assert verify_password("SenhaForte123", hashed) is True
    assert verify_password("SenhaErrada", hashed) is False
    assert verify_password("x", "invalid-format") is False


def test_session_token_roundtrip_and_tamper() -> None:
    secret = "super-hmac-secret"
    token = create_session_token(user_id="u1", username="bruno", role="supervisor", secret=secret, ttl_seconds=60)
    payload = verify_session_token(token, secret)
    assert payload is not None
    assert payload["sub"] == "u1"
    assert payload["usr"] == "bruno"
    assert payload["role"] == "supervisor"

    # Tampered signature fails
    assert verify_session_token(token[:-1] + ("0" if token[-1] != "0" else "1"), secret) is None
    # Expired token fails
    expired = create_session_token(user_id="u1", username="bruno", role="user", secret=secret, ttl_seconds=-10)
    assert verify_session_token(expired, secret) is None


def test_role_hierarchy() -> None:
    assert has_min_role("admin", "user") is True
    assert has_min_role("admin", "supervisor") is True
    assert has_min_role("admin", "admin") is True
    assert has_min_role("supervisor", "user") is True
    assert has_min_role("supervisor", "supervisor") is True
    assert has_min_role("supervisor", "admin") is False
    assert has_min_role("user", "user") is True
    assert has_min_role("user", "supervisor") is False

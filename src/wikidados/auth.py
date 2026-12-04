"""Autenticação e RBAC de 3 níveis (user / supervisor / admin) em stdlib Python."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

ROLE_LEVELS: dict[str, int] = {
    "user": 1,
    "supervisor": 2,
    "admin": 3,
}


def hash_password(password: str) -> str:
    """Gera hash scrypt com salt aleatório de 16 bytes (stdlib)."""
    if len(password) < 6:
        raise ValueError("Senha deve ter pelo menos 6 caracteres")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"{salt.hex()}:{digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt_hex, digest_hex = stored_hash.split(":", 1)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except ValueError:
        return False
    candidate = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return hmac.compare_digest(candidate, expected)


def create_session_token(
    *,
    user_id: str,
    username: str,
    role: str,
    secret: str,
    ttl_seconds: int = 86400,
) -> str:
    """Cria token compacto assinado com HMAC-SHA256 (stdlib).

    # ponytail: token HMAC stateless sem JWT externo; trocar por PyJWT se precisar de RS256/JWKS.
    """
    if role not in ROLE_LEVELS:
        raise ValueError(f"Role inválida: {role}")
    payload = {
        "sub": user_id,
        "usr": username,
        "role": role,
        "exp": int(time.time()) + ttl_seconds,
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(secret.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_session_token(token: str, secret: str) -> dict[str, Any] | None:
    if not token or "." not in token or not secret:
        return None
    b64, sig = token.split(".", 1)
    expected_sig = hmac.new(secret.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        return None
    padded = b64 + "=" * (-len(b64) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
    except Exception:
        return None
    if int(payload.get("exp", 0)) < int(time.time()):
        return None
    if payload.get("role") not in ROLE_LEVELS:
        return None
    return payload


def has_min_role(role: str, min_role: str) -> bool:
    return ROLE_LEVELS.get(role, 0) >= ROLE_LEVELS.get(min_role, 99)

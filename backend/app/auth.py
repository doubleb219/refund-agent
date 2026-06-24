"""Authentication primitives — password hashing and signed bearer tokens.

Deliberately dependency-free (Python stdlib only), in keeping with the project's
offline-first ethos:

- Passwords are hashed with PBKDF2-HMAC-SHA256 and stored as
  ``pbkdf2_sha256$<iterations>$<salt_hex>$<hash_hex>``.
- Bearer tokens are compact HS256 JWTs (header.payload.signature) signed with a
  server secret. They are stateless and carry ``sub`` (subject), ``role``
  (``customer`` | ``admin``) and ``exp`` (expiry).

This is a demo-grade stand-in for a real IdP. In production these are replaced by
OIDC/JWT issued by an auth provider plus RBAC — see docs/ARCHITECTURE.md. The
security model never relies on the token alone: refund *eligibility* is decided by
the deterministic policy engine over trusted DB fields, not by anything a token says.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from typing import Any, Optional

_PBKDF2_ITERATIONS = 200_000


# --- password hashing -------------------------------------------------------
def hash_password(password: str, *, iterations: int = _PBKDF2_ITERATIONS) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: Optional[str]) -> bool:
    if not stored:
        return False
    try:
        algo, iters, salt_hex, hash_hex = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iters)
        )
        return hmac.compare_digest(dk.hex(), hash_hex)
    except (ValueError, TypeError):
        return False


# --- signed tokens (compact HS256 JWT) --------------------------------------
def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(seg: str) -> bytes:
    return base64.urlsafe_b64decode(seg + "=" * (-len(seg) % 4))


def create_token(claims: dict[str, Any], *, secret: str, ttl_seconds: int) -> str:
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {**claims, "exp": int(time.time()) + ttl_seconds}
    signing_input = (
        _b64url_encode(json.dumps(header, separators=(",", ":")).encode())
        + "."
        + _b64url_encode(json.dumps(payload, separators=(",", ":")).encode())
    )
    sig = hmac.new(secret.encode(), signing_input.encode(), hashlib.sha256).digest()
    return signing_input + "." + _b64url_encode(sig)


def verify_token(token: Optional[str], *, secret: str) -> Optional[dict[str, Any]]:
    """Return the token's claims if the signature is valid and it has not expired,
    else None. Never raises on malformed input."""
    if not token:
        return None
    try:
        header_b64, payload_b64, sig_b64 = token.split(".")
        signing_input = f"{header_b64}.{payload_b64}"
        expected = hmac.new(secret.encode(), signing_input.encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _b64url_decode(sig_b64)):
            return None
        payload: dict[str, Any] = json.loads(_b64url_decode(payload_b64))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except (ValueError, TypeError, json.JSONDecodeError):
        return None


def bearer_token(authorization: Optional[str]) -> Optional[str]:
    """Extract the token from an ``Authorization: Bearer <token>`` header value."""
    if not authorization:
        return None
    parts = authorization.split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return None

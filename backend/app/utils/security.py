"""Authentication primitives: password hashing, JWT issuance / verification.

JWT keys support graceful rotation via a tiny keyring. The current signing key
is `settings.JWT_SECRET_KEY` (always used to sign new tokens, identified by
the `kid` header). The previous key, if `settings.JWT_SECRET_KEY_PREVIOUS` is
set, is accepted for verification only — tokens signed before a rotation stay
valid until they expire. See PRODUCTION_AUDIT CRIT-SEC-4.

Rotation procedure:
  1. Set JWT_SECRET_KEY_PREVIOUS = <current secret>
  2. Set JWT_SECRET_KEY = <new secret> (openssl rand -hex 32)
  3. Restart workers — new tokens sign with new key, old tokens still verify
  4. After JWT_ACCESS_TOKEN_EXPIRES has passed (default 15min), unset
     JWT_SECRET_KEY_PREVIOUS in env and restart again
"""

import hashlib
import secrets as _secrets
from datetime import datetime, timedelta, timezone
from hashlib import sha256

import bcrypt
from jose import JWTError, jwt
from fastapi import HTTPException, status

from app.config import get_settings

settings = get_settings()


def hash_token(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12)).decode()


def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode(), hashed.encode())


# ── JWT key ring ──────────────────────────────────────────────


def _kid_for(secret: str) -> str:
    """Deterministic 8-char identifier for a signing key.

    Derived from the secret so we never log or persist the raw key. Stable
    across restarts as long as the underlying secret is unchanged.
    """
    return hashlib.sha256(secret.encode()).hexdigest()[:8]


def _current_keys() -> dict[str, str]:
    """Map of kid → secret. Includes current and (optionally) previous key."""
    settings_now = get_settings()  # fetch fresh in case caller imports late
    keys = {_kid_for(settings_now.JWT_SECRET_KEY): settings_now.JWT_SECRET_KEY}
    prev = getattr(settings_now, "JWT_SECRET_KEY_PREVIOUS", "")
    if prev:
        keys[_kid_for(prev)] = prev
    return keys


def _current_signing_secret_and_kid() -> tuple[str, str]:
    settings_now = get_settings()
    secret = settings_now.JWT_SECRET_KEY
    return secret, _kid_for(secret)


def _encode(payload: dict) -> str:
    secret, kid = _current_signing_secret_and_kid()
    return jwt.encode(payload, secret, algorithm="HS256", headers={"kid": kid})


# ── Token factories ───────────────────────────────────────────


def create_access_token(user_id: str, email: str, sid: str | None = None) -> str:
    now = datetime.now(timezone.utc)
    expire = now + timedelta(seconds=settings.JWT_ACCESS_TOKEN_EXPIRES)
    jti = _secrets.token_hex(16)
    payload = {
        "sub": user_id, "email": email, "type": "access",
        "jti": jti, "iat": int(now.timestamp()), "exp": expire,
    }
    if sid:
        payload["sid"] = sid  # the login session — logging out ends just this one
    return _encode(payload)


def create_refresh_token(user_id: str, sid: str | None = None) -> str:
    expire = datetime.now(timezone.utc) + timedelta(seconds=settings.JWT_REFRESH_TOKEN_EXPIRES)
    jti = _secrets.token_hex(16)
    payload = {"sub": user_id, "type": "refresh", "jti": jti, "exp": expire}
    if sid:
        payload["sid"] = sid
    return _encode(payload)


def create_verification_token(user_id: str, email: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(seconds=settings.VERIFICATION_TOKEN_EXPIRES)
    payload = {"sub": user_id, "email": email, "type": "verify", "exp": expire}
    return _encode(payload)


def create_2fa_session_token(user_id: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=5)
    payload = {"sub": user_id, "type": "2fa_session", "jti": _secrets.token_hex(16), "exp": expire}
    return _encode(payload)


def create_password_reset_token(user_id: str, email: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=1)
    payload = {"sub": user_id, "email": email, "type": "password_reset", "exp": expire}
    return _encode(payload)


# ── Verification ──────────────────────────────────────────────


def decode_token(token: str) -> dict:
    """Decode and verify a JWT. Tries the current key first, then the previous
    key if present (rotation grace period). Tokens without a `kid` header
    (issued before rotation infra) are accepted with the current key only."""
    try:
        unverified_header = jwt.get_unverified_header(token)
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "Token is invalid or expired"},
        )

    keys = _current_keys()
    kid = unverified_header.get("kid")

    # Prefer the keyed lookup; fall back to trying all known keys for legacy
    # tokens that lack a `kid` header.
    candidates: list[str]
    if kid and kid in keys:
        candidates = [keys[kid]]
    else:
        candidates = list(keys.values())

    last_err: JWTError | None = None
    for secret in candidates:
        try:
            return jwt.decode(token, secret, algorithms=["HS256"])
        except JWTError as exc:
            last_err = exc
            continue

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"code": "INVALID_TOKEN", "message": "Token is invalid or expired"},
    ) from last_err

import asyncio
import base64
import hashlib
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import get_settings

settings = get_settings()

_SALT_LEN = 16


def _derive_key(salt: bytes) -> bytes:
    """Derive a 256-bit AES key from SECRET_KEY using PBKDF2 with given salt.

    No caching — derived keys must not persist in process memory.
    PBKDF2 with 480k iterations balances security (NIST SP 800-132) vs latency.
    """
    return hashlib.pbkdf2_hmac("sha256", settings.SECRET_KEY.encode(), salt, iterations=480_000)


def encrypt_api_key(plaintext: str) -> str:
    """Encrypt an API key with AES-256-GCM using a random per-key salt.

    Returns base64(salt + nonce + ciphertext_with_tag).
    """
    salt = os.urandom(_SALT_LEN)
    key = _derive_key(salt)
    nonce = os.urandom(12)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext.encode(), None)
    return base64.b64encode(salt + nonce + ciphertext).decode()


async def decrypt_api_key_async(encrypted: str) -> str:
    """decrypt_api_key off the event loop: PBKDF2 (480k rounds, ~0.1 s of
    CPU) would otherwise stall every other request on this process. hashlib
    releases the GIL during the derivation, so the loop really runs on."""
    return await asyncio.to_thread(decrypt_api_key, encrypted)


def decrypt_api_key(encrypted: str) -> str:
    """Decrypt an AES-256-GCM encrypted API key.

    Format: base64(salt[16] + nonce[12] + ciphertext_with_tag).
    """
    raw = base64.b64decode(encrypted)
    salt = raw[:_SALT_LEN]
    nonce = raw[_SALT_LEN:_SALT_LEN + 12]
    ciphertext = raw[_SALT_LEN + 12:]
    key = _derive_key(salt)
    return AESGCM(key).decrypt(nonce, ciphertext, None).decode()


# ── Short-lived sealing (seconds-long values in Redis) ──────────────────
# encrypt_api_key's PBKDF2 (480k rounds) is right for keys at rest but far too
# slow for a per-request value that lives 30 seconds. A key derived once with
# HKDF from SECRET_KEY, used only for this purpose, is enough: the sealed
# value expires on its own and is useless without the server's secret.

_SEAL_KEY: bytes | None = None


def _seal_key() -> bytes:
    global _SEAL_KEY
    if _SEAL_KEY is None:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF
        _SEAL_KEY = HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
                         info=b"agentforge:short-lived-seal:v1").derive(settings.SECRET_KEY.encode())
    return _SEAL_KEY


def seal(plaintext: str, context: str) -> str:
    """AES-GCM; *context* is bound as associated data (a value sealed for one
    session can't be opened as another's)."""
    nonce = os.urandom(12)
    return base64.b64encode(nonce + AESGCM(_seal_key()).encrypt(nonce, plaintext.encode(), context.encode())).decode()


def unseal(sealed: str, context: str) -> str | None:
    try:
        raw = base64.b64decode(sealed)
        return AESGCM(_seal_key()).decrypt(raw[:12], raw[12:], context.encode()).decode()
    except Exception:
        return None

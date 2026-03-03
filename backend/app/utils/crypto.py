import base64
import hashlib
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import get_settings

settings = get_settings()

_SALT_LEN = 16
_OLD_SALT = b"agentforge-api-key-encryption"


def _derive_key(salt: bytes) -> bytes:
    """Derive a 256-bit AES key from SECRET_KEY using PBKDF2 with given salt.

    No caching — derived keys must not persist in process memory.
    PBKDF2 with 100k iterations is ~50ms which is acceptable for crypto ops.
    """
    return hashlib.pbkdf2_hmac("sha256", settings.SECRET_KEY.encode(), salt, iterations=100_000)


def encrypt_api_key(plaintext: str) -> str:
    """Encrypt an API key with AES-256-GCM using a random per-key salt.

    Returns base64(salt + nonce + ciphertext_with_tag).
    """
    salt = os.urandom(_SALT_LEN)
    key = _derive_key(salt)
    nonce = os.urandom(12)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext.encode(), None)
    return base64.b64encode(salt + nonce + ciphertext).decode()


def decrypt_api_key(encrypted: str) -> str:
    """Decrypt an AES-256-GCM encrypted API key.

    Supports both new format (random salt) and legacy format (static salt)
    for backward compatibility.
    """
    raw = base64.b64decode(encrypted)

    # New format: 16-byte salt + 12-byte nonce + ciphertext (min 28 + 16 tag)
    if len(raw) > _SALT_LEN + 12:
        try:
            salt = raw[:_SALT_LEN]
            nonce = raw[_SALT_LEN:_SALT_LEN + 12]
            ciphertext = raw[_SALT_LEN + 12:]
            key = _derive_key(salt)
            return AESGCM(key).decrypt(nonce, ciphertext, None).decode()
        except Exception:
            pass

    # Legacy format: 12-byte nonce + ciphertext (static salt)
    nonce, ciphertext = raw[:12], raw[12:]
    key = hashlib.pbkdf2_hmac("sha256", settings.SECRET_KEY.encode(), _OLD_SALT, iterations=100_000)
    return AESGCM(key).decrypt(nonce, ciphertext, None).decode()

import base64
import hashlib
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import get_settings

settings = get_settings()

_SALT = b"agentforge-api-key-encryption"


def _derive_key() -> bytes:
    """Derive a 256-bit AES key from SECRET_KEY using PBKDF2."""
    return hashlib.pbkdf2_hmac("sha256", settings.SECRET_KEY.encode(), _SALT, iterations=100_000)


def encrypt_api_key(plaintext: str) -> str:
    """Encrypt an API key with AES-256-GCM. Returns base64(nonce + ciphertext + tag)."""
    key = _derive_key()
    nonce = os.urandom(12)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext.encode(), None)
    return base64.b64encode(nonce + ciphertext).decode()


def decrypt_api_key(encrypted: str) -> str:
    """Decrypt an AES-256-GCM encrypted API key."""
    key = _derive_key()
    raw = base64.b64decode(encrypted)
    nonce, ciphertext = raw[:12], raw[12:]
    return AESGCM(key).decrypt(nonce, ciphertext, None).decode()

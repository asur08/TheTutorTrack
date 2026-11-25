"""Application-level encryption service for sensitive data at rest.

Uses symmetric authenticated AES-128-CBC with HMAC-SHA256 via Fernet.
"""

from __future__ import annotations

import base64
import logging
import os
from typing import Optional
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from flask import current_app

logger = logging.getLogger(__name__)

# Fixed salt for key derivation from base secret when a raw 32-byte Fernet key isn't provided
_KDF_SALT = b"tutortrack-encryption-v1-salt"


def _get_fernet_instance() -> Optional[Fernet]:
    """Derive or load a Fernet instance from environment or current app config."""
    raw_key = None
    try:
        raw_key = (
            current_app.config.get("DATA_ENCRYPTION_KEY")
            or current_app.config.get("SECRET_KEY")
        )
    except RuntimeError:
        # Outside Flask application context
        pass

    if not raw_key:
        raw_key = os.environ.get("DATA_ENCRYPTION_KEY") or os.environ.get(
            "FLASK_SECRET_KEY", "dev-fallback-encryption-key-32b"
        )

    try:
        # If already a valid 32-byte url-safe base64 key, load directly
        if len(raw_key) == 44 and raw_key.endswith("="):
            return Fernet(raw_key.encode("utf-8"))
    except Exception:
        pass

    # Otherwise derive a deterministic 32-byte Fernet key using PBKDF2HMAC
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=_KDF_SALT,
        iterations=100_000,
    )
    derived_key = base64.urlsafe_b64encode(kdf.derive(raw_key.encode("utf-8")))
    return Fernet(derived_key)


def encrypt_text(plaintext: str | None) -> str | None:
    """Encrypt a plaintext string into a safe base64 ciphertext token.

    Returns:
        str | None: The encrypted token, or None if input was None or empty.
    """
    if not plaintext:
        return plaintext

    # If already encrypted (Fernet tokens start with 'gAAAAA'), return as is
    if plaintext.startswith("gAAAAA") and len(plaintext) > 80:
        return plaintext

    try:
        fernet = _get_fernet_instance()
        if not fernet:
            return plaintext
        encrypted_bytes = fernet.encrypt(plaintext.encode("utf-8"))
        return encrypted_bytes.decode("utf-8")
    except Exception as exc:
        logger.error("Encryption failed: %s", exc)
        return plaintext


def decrypt_text(ciphertext: str | None) -> str | None:
    """Decrypt a Fernet ciphertext token back into plaintext.

    If the text is not an encrypted token, or decryption fails due to a mismatched key,
    it returns the text as is without crashing (resilient fail-soft).
    """
    if not ciphertext:
        return ciphertext

    # Fast return if obviously not a Fernet ciphertext
    if not (ciphertext.startswith("gAAAAA") and len(ciphertext) > 80):
        return ciphertext

    try:
        fernet = _get_fernet_instance()
        if not fernet:
            return ciphertext
        decrypted_bytes = fernet.decrypt(ciphertext.encode("utf-8"))
        return decrypted_bytes.decode("utf-8")
    except InvalidToken:
        logger.warning("Decryption failed: Invalid token or mismatched encryption key")
        return ciphertext
    except Exception as exc:
        logger.error("Decryption error: %s", exc)
        return ciphertext

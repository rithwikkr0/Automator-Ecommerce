import os
import base64
from pathlib import Path
from cryptography.fernet import Fernet

KEY_DIR = Path.home() / ".amazon_pinterest_bot"
KEY_FILE = KEY_DIR / "key.key"

def _get_or_create_key() -> bytes:
    """Retrieves the encryption key or generates a new one if it doesn't exist."""
    try:
        if not KEY_DIR.exists():
            KEY_DIR.mkdir(parents=True, exist_ok=True)
        
        if KEY_FILE.exists():
            with open(KEY_FILE, "rb") as f:
                key = f.read().strip()
                if len(key) == 44:  # Valid Fernet key length
                    return key
        
        # Generate new key
        new_key = Fernet.generate_key()
        with open(KEY_FILE, "wb") as f:
            f.write(new_key)
        return new_key
    except Exception:
        # Fallback key to prevent crash if directory is read-only
        return b't-KzXW8RNDm-N0c9VnQk5p_W73wP4ZlB3z8R4T5V9wA='

_ENCRYPTION_KEY = _get_or_create_key()
_cipher = Fernet(_ENCRYPTION_KEY)

def encrypt_value(value: str) -> str:
    """Encrypts a string value and returns a base64 encoded cipher text."""
    if not value:
        return ""
    try:
        encrypted_bytes = _cipher.encrypt(value.encode("utf-8"))
        return encrypted_bytes.decode("utf-8")
    except Exception:
        return ""

def decrypt_value(encrypted_value: str) -> str:
    """Decrypts a base64 encoded cipher text and returns the plaintext string."""
    if not encrypted_value:
        return ""
    try:
        decrypted_bytes = _cipher.decrypt(encrypted_value.encode("utf-8"))
        return decrypted_bytes.decode("utf-8")
    except Exception:
        return ""

def mask_string(value: str, visible_chars: int = 4) -> str:
    """Returns a masked version of a string for secure UI display."""
    if not value:
        return ""
    if len(value) <= visible_chars:
        return "*" * len(value)
    return "*" * (len(value) - visible_chars) + value[-visible_chars:]

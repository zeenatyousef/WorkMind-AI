from datetime import datetime, timedelta, timezone
from typing import Any, Union, Dict
from jose import jwt
from cryptography.fernet import Fernet
import json
import bcrypt

from app.core.config import settings

# Fernet encryption for storing API keys securely
fernet = Fernet(settings.ENCRYPTION_KEY.encode())


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain text password against its hashed value."""
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            hashed_password.encode("utf-8")
        )
    except Exception:
        return False


def get_password_hash(password: str) -> str:
    """Hash a plain text password using bcrypt."""
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode("utf-8"), salt)
    return hashed.decode("utf-8")


def create_access_token(subject: Union[str, Any], expires_delta: timedelta = None) -> str:
    """Generate a JWT access token for the authenticated user."""
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    
    to_encode = {"exp": expire, "sub": str(subject)}
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return encoded_jwt


def encrypt_api_keys(api_keys: Dict[str, str]) -> str:
    """Encrypt a dictionary of API keys to a secure base64 string."""
    try:
        serialized = json.dumps(api_keys).encode()
        encrypted = fernet.encrypt(serialized)
        return encrypted.decode()
    except Exception as e:
        raise ValueError(f"Failed to encrypt API keys: {str(e)}")


def decrypt_api_keys(encrypted_keys_str: str) -> Dict[str, str]:
    """Decrypt a base64 string back into a dictionary of API keys."""
    if not encrypted_keys_str or encrypted_keys_str == "{}":
        return {}
    try:
        decrypted = fernet.decrypt(encrypted_keys_str.encode())
        return json.loads(decrypted.decode())
    except Exception as e:
        # Fallback if decryption fails (e.g. key mismatch)
        return {}


def get_gemini_api_key(encrypted_keys_str: str = "{}") -> str | None:
    """Resolve the Gemini API key to use for a request.

    Priority:
    1. GEMINI_API_KEY set in backend/.env (project-level key, configured once).
    2. A per-user key saved via the Exclusions & Privacy tab, if the .env key is
       not set (kept as an optional override so the Settings UI still works).
    """
    if settings.GEMINI_API_KEY:
        return settings.GEMINI_API_KEY
    return decrypt_api_keys(encrypted_keys_str).get("gemini")

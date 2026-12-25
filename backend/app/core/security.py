from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional
import hashlib
import hmac
import secrets
from jose import JWTError, jwt
from app.core.config import get_settings

settings = get_settings()

# Note: Using PBKDF2-HMAC-SHA256 from Python stdlib avoids bcrypt/passlib version conflicts
# while remaining cryptographically strong for password hashing.
PBKDF2_ITERATIONS = 100_000


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    )
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${dk.hex()}"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        scheme, iter_str, salt, stored_hex = hashed_password.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            plain_password.encode("utf-8"),
            salt.encode("utf-8"),
            int(iter_str),
        )
        return hmac.compare_digest(dk.hex(), stored_hex)
    except Exception:
        return False


def create_access_token(data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_access_token(token: str) -> Optional[Dict[str, Any]]:
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        return None


ROLE_PERMISSIONS = {
    "administrator": {"*"},
    "treasury_manager": {
        "read",
        "investigate",
        "optimize",
        "simulate",
        "submit_approval",
        "approve_low",
        "export_reports",
        "reset_demo",
    },
    "treasury_analyst": {
        "read",
        "investigate",
        "optimize",
        "simulate",
        "submit_approval",
        "export_reports",
    },
    "approver": {
        "read",
        "approve",
        "reject",
        "export_reports",
    },
    "viewer": {
        "read",
        "export_reports",
    },
}


def has_permission(role: str, permission: str) -> bool:
    perms = ROLE_PERMISSIONS.get(role.lower(), set())
    return "*" in perms or permission in perms

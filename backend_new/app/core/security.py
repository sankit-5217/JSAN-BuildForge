"""Security utilities: password hashing, JWT, Entra ID validation."""
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

from jose import jwt, JWTError
from passlib.context import CryptContext
from pydantic import BaseModel

from app.core.config import settings


# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    """Hash a password."""
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its hash."""
    return pwd_context.verify(plain_password, hashed_password)


# JWT Token Models
class TokenPayload(BaseModel):
    """JWT token payload structure."""
    sub: str  # user ID
    email: str
    name: str
    roles: List[str]  # global roles
    project_roles: Dict[str, str] = {}  # project_id -> role
    exp: int
    iat: int
    jti: str  # unique token ID for revocation
    type: str = "access"  # access or refresh


class Token(BaseModel):
    """Token response model."""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds


# JWT Functions
def create_token(
    payload: TokenPayload,
    private_key: Optional[str] = None,
    algorithm: Optional[str] = None,
) -> str:
    """Create a JWT token."""
    key = private_key or settings.JWT_PRIVATE_KEY
    algo = algorithm or settings.JWT_ALGORITHM
    return jwt.encode(payload.model_dump(), key, algorithm=algo)


def decode_token(token: str, public_key: Optional[str] = None) -> TokenPayload:
    """Decode and validate a JWT token."""
    key = public_key or settings.JWT_PUBLIC_KEY
    try:
        payload = jwt.decode(
            token,
            key,
            algorithms=[settings.JWT_ALGORITHM],
            options={"verify_aud": False},
        )
        return TokenPayload(**payload)
    except JWTError as e:
        raise ValueError(f"Invalid token: {e}")


def create_access_token(
    user_id: str,
    email: str,
    name: str,
    roles: List[str],
    project_roles: Dict[str, str],
) -> str:
    """Create a short-lived access token."""
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = TokenPayload(
        sub=user_id,
        email=email,
        name=name,
        roles=roles,
        project_roles=project_roles,
        exp=int(exp.timestamp()),
        iat=int(now.timestamp()),
        jti=str(uuid4()),
        type="access",
    )
    return create_token(payload)


def create_refresh_token(user_id: str) -> str:
    """Create a long-lived refresh token."""
    now = datetime.now(timezone.utc)
    exp = now + timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS)
    payload = TokenPayload(
        sub=user_id,
        email="",
        name="",
        roles=[],
        exp=int(exp.timestamp()),
        iat=int(now.timestamp()),
        jti=str(uuid4()),
        type="refresh",
    )
    return create_token(payload)


def create_token_pair(
    user_id: str,
    email: str,
    name: str,
    roles: List[str],
    project_roles: Dict[str, str],
) -> Token:
    """Create both access and refresh tokens."""
    access = create_access_token(user_id, email, name, roles, project_roles)
    refresh = create_refresh_token(user_id)
    return Token(
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


# Entra ID Token Validation
class EntraTokenClaims(BaseModel):
    """Entra ID token claims."""
    sub: str  # object ID
    oid: str  # object ID (same as sub)
    preferred_username: str  # email/UPN
    name: Optional[str] = None
    given_name: Optional[str] = None
    family_name: Optional[str] = None
    email: Optional[str] = None
    tid: str  # tenant ID
    aud: str  # audience (client ID)
    iss: str  # issuer
    exp: int
    iat: int
    scp: Optional[str] = None  # scopes
    roles: List[str] = []


async def validate_entra_token(access_token: str) -> Optional[EntraTokenClaims]:
    """
    Validate an Entra ID access token.
    In production, this should use MSAL or fetch JWKS from Microsoft.
    For now, we decode without verification (dev only).
    """
    try:
        # TODO: Implement proper JWKS validation in production
        # For development, decode without verification
        # jwt.decode requires a key even with verify_signature=False
        payload = jwt.decode(
            access_token,
            key="",  # dummy key, not used when verify_signature=False
            options={"verify_signature": False, "verify_aud": False},
        )
        return EntraTokenClaims(**payload)
    except JWTError:
        return None


# API Key Generation
def generate_api_key() -> tuple[str, str]:
    """
    Generate an API key.
    Returns: (full_key, key_hash)
    """
    import secrets
    import hashlib

    # Format: bf_<random>
    random_part = secrets.token_urlsafe(32)
    full_key = f"bf_{random_part}"
    key_hash = hashlib.sha256(full_key.encode()).hexdigest()
    return full_key, key_hash


def get_api_key_prefix(full_key: str) -> str:
    """Get the prefix for display (first 8 chars after bf_)."""
    return full_key[:12]  # bf_ + 8 chars


def verify_token(token: str) -> Dict[str, Any]:
    """Verify a JWT token and return its payload."""
    return decode_token(token).model_dump()
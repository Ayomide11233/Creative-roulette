from datetime import datetime, timedelta, timezone

import jwt
from passlib.context import CryptContext

from app.core.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(raw: str) -> str:
    return pwd_context.hash(raw)


def verify_password(raw: str, hashed: str) -> bool:
    return pwd_context.verify(raw, hashed)


def create_access_token(subject: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {"sub": subject, "exp": expire, "iat": datetime.now(timezone.utc)}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def _decode(token: str) -> dict | None:
    """Verify signature and expiry. Only the configured algorithm is accepted, so a token
    can't switch itself to 'none' or to a different algorithm."""
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm],
                          options={"require": ["exp", "sub"]})
    except jwt.PyJWTError:
        return None


def decode_token(token: str) -> str | None:
    payload = _decode(token)
    return payload.get("sub") if payload else None


def token_expiry(token: str) -> datetime | None:
    """When a valid token expires, or None if it isn't valid."""
    payload = _decode(token)
    exp = payload.get("exp") if payload else None
    return datetime.fromtimestamp(exp, tz=timezone.utc) if isinstance(exp, (int, float)) else None

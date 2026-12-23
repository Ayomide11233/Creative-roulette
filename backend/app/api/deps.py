import uuid
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_token
from app.db.session import get_db
from app.models import User

bearer = HTTPBearer(auto_error=False)

DbSession = Annotated[Session, Depends(get_db)]


def _user_id(subject: str | None) -> uuid.UUID | None:
    try:
        return uuid.UUID(subject) if subject else None
    except ValueError:
        return None


def get_current_user(
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)] = None,
) -> User:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Sign in to continue.")
    user_id = _user_id(decode_token(credentials.credentials))
    if not user_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Session expired. Sign in again.")
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Account not found.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_optional_user(
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)] = None,
) -> User | None:
    """The signed-in user, or None. For endpoints that also serve signed-out visitors."""
    if credentials is None:
        return None
    user_id = _user_id(decode_token(credentials.credentials))
    return db.get(User, user_id) if user_id else None


OptionalUser = Annotated[User | None, Depends(get_optional_user)]
BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]

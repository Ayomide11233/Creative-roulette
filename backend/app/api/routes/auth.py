from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession
from app.core.security import create_access_token, hash_password, verify_password
from app.models import User
from app.schemas import LoginIn, RegisterIn, TokenOut, UserOut

from app.services.llm.ratelimit import SlidingWindowLimiter

router = APIRouter(prefix="/auth", tags=["auth"])

# Per address and per account, so one attacker can't guess many passwords quickly, and one
# account can't be hammered from many addresses.
login_by_ip = SlidingWindowLimiter(20, 300.0)
login_by_email = SlidingWindowLimiter(10, 300.0)
register_by_ip = SlidingWindowLimiter(10, 3600.0)
TOO_MANY = "Too many attempts. Wait a few minutes and try again."


def _ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterIn, db: DbSession, request: Request):
    if not register_by_ip.allow(_ip(request)):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail=TOO_MANY)
    email = payload.email.lower()
    if db.scalar(select(User).where(func.lower(User.email) == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="That email already has an account.")
    if db.scalar(select(User).where(User.handle == payload.handle)):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="That handle is taken.")
    user = User(
        email=email,
        handle=payload.handle,
        display_name=payload.display_name,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.flush()
    return TokenOut(access_token=create_access_token(str(user.id)), user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenOut)
def login(payload: LoginIn, db: DbSession, request: Request):
    if not (login_by_ip.allow(_ip(request)) and login_by_email.allow(payload.email.lower())):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail=TOO_MANY)
    user = db.scalar(select(User).where(func.lower(User.email) == payload.email.lower()))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Email or password is wrong.")
    return TokenOut(access_token=create_access_token(str(user.id)), user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return UserOut.model_validate(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(user: CurrentUser):
    """Sign-in tokens are stateless, so signing out is mostly the browser forgetting its token.
    The server's part: drop any session-only AI key this user connected."""
    from app.services.llm.keystore import keystore

    keystore.clear(user.id)

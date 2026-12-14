from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import settings

_ph = PasswordHasher()
_bearer = HTTPBearer(auto_error=False)
ACCESS_MINUTES = 60 * 12
REFRESH_DAYS = 14


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _ph.verify(password_hash, password)
    except Exception:
        return False


def _create_token(subject: str, role: str, token_type: str, expires_delta: timedelta) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "role": role,
        "type": token_type,
        "iat": now,
        "exp": now + expires_delta,
    }
    return jwt.encode(payload, settings.aqualens_jwt_secret, algorithm="HS256")


def create_access_token(email: str, role: str) -> str:
    return _create_token(email, role, "access", timedelta(minutes=ACCESS_MINUTES))


def create_refresh_token(email: str, role: str) -> str:
    return _create_token(email, role, "refresh", timedelta(days=REFRESH_DAYS))


def decode_token(token: str, expected_type: str = "access") -> dict:
    try:
        payload = jwt.decode(token, settings.aqualens_jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token") from exc
    if payload.get("type") != expected_type:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong token type")
    return payload


def make_auth_dependencies():
    """Factory returning (get_current_user, require_roles) with proper DB dependency."""
    from fastapi import Depends as _D

    from ..db.database import get_db
    from ..db.models import User

    def current_user(
        credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
        db: Session = Depends(get_db),
    ) -> User:
        if credentials is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required")
        payload = decode_token(credentials.credentials, "access")
        user = db.query(User).filter(User.email == payload.get("sub")).first()
        if not user or not user.is_active:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found or inactive")
        return user

    def require_roles(*roles: str):
        def checker(user: User = Depends(current_user)) -> User:
            if user.role not in roles:
                raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")
            return user

        return checker

    return current_user, require_roles


get_current_user_dep, _require_roles_factory = make_auth_dependencies()


def require_roles(*roles: str):
    return _require_roles_factory(*roles)

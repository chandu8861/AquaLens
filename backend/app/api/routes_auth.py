from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..core.rate_limit import limiter
from ..core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user_dep,
    hash_password,
    verify_password,
)
from ..db.database import get_db
from ..db.models import User
from ..schemas.schemas import LoginRequest, RefreshRequest, RegisterRequest
from .helpers import user_dict

router = APIRouter(prefix="/auth", tags=["auth"])


def _issue_tokens(user: User) -> dict:
    return {
        "access_token": create_access_token(user.email, user.role),
        "refresh_token": create_refresh_token(user.email, user.role),
        "token_type": "bearer",
        "user": user_dict(user),
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
@limiter.limit("30/minute")
def register(body: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == body.email.lower()).first():
        raise HTTPException(400, "Email already registered")
    user = User(email=body.email.lower(), full_name=body.full_name, password_hash=hash_password(body.password), role="citizen", is_active=True)
    db.add(user)
    db.commit()
    db.refresh(user)
    return _issue_tokens(user)


@router.post("/login")
@limiter.limit("60/minute")
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == body.email.lower()).first()
    if not user or not verify_password(body.password, user.password_hash) or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    return _issue_tokens(user)


@router.post("/refresh")
def refresh(body: RefreshRequest, db: Session = Depends(get_db)):
    payload = decode_token(body.refresh_token, "refresh")
    user = db.query(User).filter(User.email == payload.get("sub")).first()
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found")
    return _issue_tokens(user)


@router.get("/me")
def me(user: User = Depends(get_current_user_dep)):
    return user_dict(user)

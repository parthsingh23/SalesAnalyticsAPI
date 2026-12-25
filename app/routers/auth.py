from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from jwt import InvalidTokenError
from pydantic import field_validator
from sqlalchemy.exc import IntegrityError
from sqlmodel import Field, SQLModel, Session, select

from app.database import get_session
from app.models import RevokedToken, User
from app.rate_limit import SlidingWindowRateLimiter
from app.security import (
    DUMMY_PASSWORD_HASH,
    MAX_PASSWORD_BYTES,
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user,
    hash_password,
    oauth2_scheme,
    revoke_token,
    verify_password,
)

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)

login_rate_limit = SlidingWindowRateLimiter(max_requests=10, window_seconds=60)
register_rate_limit = SlidingWindowRateLimiter(max_requests=5, window_seconds=60)
refresh_rate_limit = SlidingWindowRateLimiter(max_requests=20, window_seconds=60)


class RegistrationRequest(SQLModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=MAX_PASSWORD_BYTES)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        value = value.strip().lower()
        if "@" not in value or value.startswith("@") or value.endswith("@"):
            raise ValueError("A valid email address is required.")
        if any(ch.isspace() for ch in value):
            raise ValueError("A valid email address is required.")
        return value

    @field_validator("password")
    @classmethod
    def validate_password_bytes(cls, value: str) -> str:
        if len(value.encode("utf-8")) > MAX_PASSWORD_BYTES:
            raise ValueError(f"Password must not exceed {MAX_PASSWORD_BYTES} UTF-8 bytes.")
        return value


class RefreshRequest(SQLModel):
    refresh_token: str = Field(min_length=10, max_length=2048)


class LogoutRequest(SQLModel):
    refresh_token: str | None = Field(default=None, max_length=2048)


@router.post("/register", dependencies=[Depends(register_rate_limit)])
def register(
    registration: RegistrationRequest,
    session: Session = Depends(get_session),
):
    email = registration.email
    existing_user = session.exec(select(User).where(User.email == email)).first()

    if existing_user:
        raise HTTPException(
            status_code=400,
            detail="Email already registered",
        )

    user = User(
        email=email,
        hashed_password=hash_password(registration.password),
        role="viewer",
    )

    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="Email already registered")
    session.refresh(user)

    return {
        "message": "User registered successfully",
        "user_id": user.id,
        "email": user.email,
        "role": user.role,
    }


@router.post("/login", dependencies=[Depends(login_rate_limit)])
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    session: Session = Depends(get_session),
):
    normalized_email = form_data.username.strip().lower()
    user = session.exec(select(User).where(User.email == normalized_email)).first()

    # Always run password verification against either the user's hash or a dummy hash
    # to avoid timing-based email enumeration.
    hashed_password = user.hashed_password if user else DUMMY_PASSWORD_HASH
    password_valid = verify_password(form_data.password, hashed_password)

    if not user or not password_valid:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password",
        )

    return {
        "access_token": create_access_token({"sub": user.email}),
        "refresh_token": create_refresh_token({"sub": user.email}),
        "token_type": "bearer",
    }


@router.post("/refresh", dependencies=[Depends(refresh_rate_limit)])
def refresh(
    body: RefreshRequest,
    session: Session = Depends(get_session),
):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired refresh token",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = decode_token(body.refresh_token, expected_type="refresh")
        email = payload.get("sub")
        jti = payload.get("jti")
        if not email or not isinstance(email, str) or not jti:
            raise credentials_exception
    except InvalidTokenError:
        raise credentials_exception

    row = session.exec(
        select(User, RevokedToken.id)
        .outerjoin(RevokedToken, RevokedToken.jti == jti)
        .where(User.email == email)
    ).first()

    if not row or row[1] is not None:
        raise credentials_exception

    # Rotate refresh token: revoke the old one before issuing a new pair
    revoke_token(session, payload)

    user = row[0]
    return {
        "access_token": create_access_token({"sub": user.email}),
        "refresh_token": create_refresh_token({"sub": user.email}),
        "token_type": "bearer",
    }


@router.post("/logout")
def logout(
    body: LogoutRequest | None = None,
    token: str = Depends(oauth2_scheme),
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    access_payload = decode_token(token, expected_type="access")
    revoke_token(session, access_payload)

    if body and body.refresh_token:
        try:
            refresh_payload = decode_token(body.refresh_token, expected_type="refresh")
            if refresh_payload.get("sub") == current_user.email:
                revoke_token(session, refresh_payload)
        except InvalidTokenError:
            pass

    return {"message": "Logged out successfully"}


@router.get("/me")
def get_me(current_user: User = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "email": current_user.email,
        "role": current_user.role,
    }

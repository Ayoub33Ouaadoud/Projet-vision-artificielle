"""Local account authentication and API-key/session authorization."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import API_AUTH_MODE, API_KEY
from app.database import get_db
from app.models import AuthSession, User

EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
SESSION_LIFETIME_HOURS = 24
MAX_FAILED_LOGIN_ATTEMPTS = 5
LOCKOUT_MINUTES = 15


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserRead


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), 200_000)
    return f"pbkdf2_sha256$200000${salt}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, rounds_text, salt, expected = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), int(rounds_text))
        return hmac.compare_digest(digest.hex(), expected)
    except (ValueError, OverflowError):
        return False


def create_session(db: Session, user: User) -> AuthResponse:
    token = secrets.token_urlsafe(48)
    token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
    expires = datetime.now(timezone.utc) + timedelta(hours=SESSION_LIFETIME_HOURS)
    db.add(AuthSession(user_id=user.id, token_hash=token_hash, expires_at=expires))
    db.commit()
    return AuthResponse(
        access_token=token,
        expires_in=SESSION_LIFETIME_HOURS * 3600,
        user=UserRead.model_validate(user),
    )


def get_bearer_token(authorization: str | None) -> str:
    if not authorization:
        return ""
    scheme, _, value = authorization.partition(" ")
    return value.strip() if scheme.lower() == "bearer" else ""


def find_session(db: Session, authorization: str | None) -> User | None:
    token = get_bearer_token(authorization)
    if not token:
        return None
    token_hash = hashlib.sha256(token.encode("ascii", errors="ignore")).hexdigest()
    auth_session = db.scalar(select(AuthSession).where(AuthSession.token_hash == token_hash))
    if auth_session is None:
        return None
    expires = auth_session.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= datetime.now(timezone.utc):
        db.delete(auth_session)
        db.commit()
        return None
    user = db.get(User, auth_session.user_id)
    if user is None or not user.is_active:
        return None
    return user


def require_api_key(
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
    db: Session | None = Depends(get_db),
) -> None:
    """Allow a valid API key or a local authenticated session when API auth is required."""
    if API_AUTH_MODE.lower() != "required":
        return
    if not API_KEY:
        raise HTTPException(status_code=503, detail="API_AUTH_MODE=required mais API_KEY est absent")
    if db is not None and find_session(db, authorization) is not None:
        return
    presented = get_bearer_token(authorization)
    if not presented or not hmac.compare_digest(presented, API_KEY):
        raise HTTPException(status_code=401, detail="Connexion ou clé API requise", headers={"WWW-Authenticate": "Bearer"})


def require_role(*allowed_roles: str):
    def dependency(authorization: Annotated[str | None, Header()] = None, db: Session = Depends(get_db)) -> User:
        user = find_session(db, authorization)
        if user is None:
            raise HTTPException(status_code=401, detail="Session expirée ou requise", headers={"WWW-Authenticate": "Bearer"})
        if user.role not in allowed_roles:
            raise HTTPException(status_code=403, detail="Droits insuffisants pour cette opération")
        return user

    return dependency


router = APIRouter(prefix="/api/auth")


@router.post("/register", response_model=AuthResponse, status_code=201)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> AuthResponse:
    email = payload.email.strip().lower()
    full_name = payload.full_name.strip()
    if not EMAIL_PATTERN.match(email):
        raise HTTPException(status_code=422, detail="Adresse e-mail invalide")
    if len(full_name) < 2:
        raise HTTPException(status_code=422, detail="Nom complet requis")
    if db.scalar(select(User).where(User.email == email)) is not None:
        raise HTTPException(status_code=409, detail="Un compte existe déjà avec cette adresse e-mail")
    user = User(email=email, full_name=full_name, role="agent", password_hash=hash_password(payload.password), is_active=True)
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Un compte existe déjà avec cette adresse e-mail") from exc
    db.refresh(user)
    return create_session(db, user)


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        raise HTTPException(status_code=401, detail="E-mail ou mot de passe incorrect")

    now = datetime.now(timezone.utc)
    locked_until = user.locked_until
    if locked_until is not None:
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        if locked_until > now:
            raise HTTPException(status_code=423, detail="Compte temporairement verrouillé; réessayez plus tard")
        user.locked_until = None

    if not user.is_active or not verify_password(payload.password, user.password_hash):
        user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
        if user.failed_login_attempts >= MAX_FAILED_LOGIN_ATTEMPTS:
            user.locked_until = now + timedelta(minutes=LOCKOUT_MINUTES)
        db.commit()
        raise HTTPException(status_code=401, detail="E-mail ou mot de passe incorrect")

    user.failed_login_attempts = 0
    user.locked_until = None
    db.commit()
    return create_session(db, user)


@router.get("/me", response_model=UserRead)
def current_user(authorization: Annotated[str | None, Header()] = None, db: Session = Depends(get_db)) -> User:
    user = find_session(db, authorization)
    if user is None:
        raise HTTPException(status_code=401, detail="Session expirée ou requise", headers={"WWW-Authenticate": "Bearer"})
    return user


@router.post("/logout", status_code=204)
def logout(authorization: Annotated[str | None, Header()] = None, db: Session = Depends(get_db)) -> None:
    token = get_bearer_token(authorization)
    if token:
        token_hash = hashlib.sha256(token.encode("ascii", errors="ignore")).hexdigest()
        auth_session = db.scalar(select(AuthSession).where(AuthSession.token_hash == token_hash))
        if auth_session:
            db.delete(auth_session)
            db.commit()


@router.post("/logout-all", status_code=204)
def logout_all(
    authorization: Annotated[str | None, Header()] = None,
    db: Session = Depends(get_db),
) -> None:
    user = find_session(db, authorization)
    if user is None:
        raise HTTPException(status_code=401, detail="Session expirée ou requise", headers={"WWW-Authenticate": "Bearer"})
    sessions = db.scalars(select(AuthSession).where(AuthSession.user_id == user.id)).all()
    for auth_session in sessions:
        db.delete(auth_session)
    db.commit()


@router.post("/password")
def change_password(
    payload: ChangePasswordRequest,
    authorization: Annotated[str | None, Header()] = None,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    user = find_session(db, authorization)
    if user is None:
        raise HTTPException(status_code=401, detail="Session expirée ou requise", headers={"WWW-Authenticate": "Bearer"})
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=401, detail="Mot de passe actuel incorrect")
    if payload.current_password == payload.new_password:
        raise HTTPException(status_code=422, detail="Le nouveau mot de passe doit être différent")
    user.password_hash = hash_password(payload.new_password)
    token_hashes = db.scalars(select(AuthSession).where(AuthSession.user_id == user.id)).all()
    for auth_session in token_hashes:
        db.delete(auth_session)
    db.commit()
    return {"detail": "Mot de passe modifié; toutes les sessions ont été déconnectées"}

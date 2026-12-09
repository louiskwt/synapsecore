import hashlib
import hmac
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from pwdlib import PasswordHash
from pwdlib.exceptions import PwdlibError
from pydantic import BaseModel, Field, field_validator
from sqlmodel import select

from synapsecore.db import SessionDep
from synapsecore.tables import AuthSession, User

router = APIRouter(prefix="/v1/auth", tags=["auth"])

password_hasher = PasswordHash.recommended()
SESSION_DAYS = 30


class RegisterBody(BaseModel):
    email: str
    password: str = Field(min_length=8)
    name: str = Field(min_length=1, max_length=120)
    inviteCode: str

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _normalize_email(value)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("name is required")
        return name


class LoginBody(BaseModel):
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _normalize_email(value)


class Account(BaseModel):
    id: str
    email: str
    name: str


class SessionResponse(BaseModel):
    token: str
    user: Account


class CurrentAuth:
    def __init__(self, user: User, token_hash: str) -> None:
        self.user = user
        self.token_hash = token_hash


def _normalize_email(value: str) -> str:
    email = value.strip().lower()
    local, separator, domain = email.partition("@")
    if separator != "@" or not local or not domain or "@" in domain:
        raise ValueError("email must contain one @")
    return email


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _bearer_token(authorization: str | None) -> str | None:
    if authorization is None:
        return None
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return None
    return token.strip()


def _invite_matches(code: str) -> bool:
    expected = os.environ.get("SYNAPSECORE_INVITE_CODE", "")
    if not expected:
        return False
    given = code.encode()
    want = expected.encode()
    if len(given) != len(want):
        return False
    return hmac.compare_digest(given, want)


def _account(user: User) -> Account:
    return Account(id=user.id, email=user.email, name=user.name)


def _find_user(session: SessionDep, email: str) -> User | None:
    return session.exec(select(User).where(User.email == email)).first()


def _issue_session(session: SessionDep, user: User) -> str:
    raw = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    session.add(
        AuthSession(
            token_hash=_token_hash(raw),
            user_id=user.id,
            created_at=now,
            expires_at=now + timedelta(days=SESSION_DAYS),
        )
    )
    return raw


def require_auth(
    session: SessionDep,
    authorization: Annotated[str | None, Header()] = None,
) -> CurrentAuth:
    token = _bearer_token(authorization)
    if token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign in required"
        )
    digest = _token_hash(token)
    row = session.get(AuthSession, digest)
    if row is None or _as_utc(row.expires_at) <= datetime.now(timezone.utc):
        if row is not None:
            session.delete(row)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign in required"
        )
    user = session.get(User, row.user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign in required"
        )
    return CurrentAuth(user, digest)


CurrentDep = Annotated[CurrentAuth, Depends(require_auth)]


def _password_matches(password: str, hashed: str) -> bool:
    try:
        return bool(password_hasher.verify(password, hashed))
    except PwdlibError:
        return False


@router.post("/register", response_model=SessionResponse)
def register(body: RegisterBody, session: SessionDep) -> SessionResponse:
    if not _invite_matches(body.inviteCode):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Invite code is wrong"
        )
    if _find_user(session, body.email) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Email is already registered"
        )
    user = User(
        id=str(uuid.uuid4()),
        email=body.email,
        password_hash=password_hasher.hash(body.password),
        name=body.name,
        created_at=datetime.now(timezone.utc),
    )
    session.add(user)
    session.flush()
    token = _issue_session(session, user)
    return SessionResponse(token=token, user=_account(user))


@router.post("/login", response_model=SessionResponse)
def login(body: LoginBody, session: SessionDep) -> SessionResponse:
    user = _find_user(session, body.email)
    if user is None or not _password_matches(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email or password is wrong",
        )
    token = _issue_session(session, user)
    return SessionResponse(token=token, user=_account(user))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(current: CurrentDep, session: SessionDep) -> Response:
    row = session.get(AuthSession, current.token_hash)
    if row is not None:
        session.delete(row)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=Account)
def me(current: CurrentDep) -> Account:
    return _account(current.user)

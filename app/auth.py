"""Password hashing, bearer tokens, and the current-user dependency.

Tokens are 256-bit random strings. Only sha256(token) is stored, so a
database leak does not leak usable tokens. The same token authenticates
the REST API and the MCP endpoint.
"""

import hashlib
import secrets
import uuid
from datetime import timedelta
from typing import Optional

import bcrypt
from fastapi import Depends, HTTPException, Request
from sqlmodel import Session, select

from app.db import get_session
from app.models import AuthToken, User, utcnow

TOKEN_PREFIX = "twg_"
WEB_TOKEN_TTL = timedelta(days=30)
# Used when the email is unknown, so login takes the same time either way.
_DUMMY_HASH = bcrypt.hashpw(b"timing-equaliser", bcrypt.gensalt()).decode()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: Optional[str]) -> bool:
    ok = bcrypt.checkpw(password.encode(), (password_hash or _DUMMY_HASH).encode())
    return ok and password_hash is not None


def _digest(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def issue_token(session: Session, user_id: uuid.UUID, ttl: Optional[timedelta]) -> str:
    """Create a token row (caller commits) and return the raw token, shown once."""
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    expires_at = utcnow() + ttl if ttl else None
    session.add(AuthToken(token_hash=_digest(token), user_id=user_id, expires_at=expires_at))
    return token


def user_id_for_token(session: Session, token: str) -> Optional[uuid.UUID]:
    row = session.exec(select(AuthToken).where(AuthToken.token_hash == _digest(token))).first()
    if row is None or row.revoked_at is not None:
        return None
    if row.expires_at is not None and row.expires_at <= utcnow():
        return None
    return row.user_id


def revoke_token(session: Session, token: str) -> None:
    row = session.exec(select(AuthToken).where(AuthToken.token_hash == _digest(token))).first()
    if row is not None and row.revoked_at is None:
        row.revoked_at = utcnow()
        session.add(row)


def bearer_token(request: Request) -> str:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "missing bearer token", headers={"WWW-Authenticate": "Bearer"})
    return token.strip()


def current_user(token: str = Depends(bearer_token), session: Session = Depends(get_session)) -> User:
    user_id = user_id_for_token(session, token)
    user = session.get(User, user_id) if user_id else None
    if user is None:
        raise HTTPException(401, "invalid or expired token", headers={"WWW-Authenticate": "Bearer"})
    return user


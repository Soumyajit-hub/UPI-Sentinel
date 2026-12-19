import hashlib
import hmac
import os
import secrets
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import audit
from .db import get_session
from .models import User

SECRET = os.getenv("JWT_SECRET") or secrets.token_hex(32)   # set JWT_SECRET in production
bearer = HTTPBearer(auto_error=False)
_fails = defaultdict(list)


def hash_pw(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 120_000).hex()


def make_user(username: str, role: str, password: str) -> User:
    salt = secrets.token_hex(16)
    return User(username=username, role=role, salt=salt, pw_hash=hash_pw(password, salt))


def check_rate_limit(username: str):
    now = time.time()
    _fails[username] = [t for t in _fails[username] if now - t < 60]
    if len(_fails[username]) >= 5:
        raise HTTPException(429, "Too many failed attempts. Wait a minute and try again.")


def login(session: Session, username: str, password: str) -> dict:
    check_rate_limit(username)
    user = session.get(User, username)
    ok = user and hmac.compare_digest(user.pw_hash, hash_pw(password, user.salt))
    if not ok:
        _fails[username].append(time.time())
        _last_fail[username] = time.time()
        raise HTTPException(401, "Wrong username or password.")
    token = jwt.encode({"sub": user.username, "role": user.role,
                        "exp": datetime.now(timezone.utc) + timedelta(hours=12)}, SECRET, algorithm="HS256")
    return {"token": token, "username": user.username, "role": user.role}


HINT_WINDOW = 600   # seconds after a failed sign-in during which the hint may be shown
_last_fail = {}


def password_hint(session: Session, username: str) -> dict:
    """DEMO ONLY. Reveals the demo password to someone who has just failed to sign in, so the
    demo works without an email service. Turn it off with SHOW_PASSWORD_HINT=false."""
    if os.getenv("SHOW_PASSWORD_HINT", "true").strip().lower() not in ("1", "true", "yes", "on"):
        raise HTTPException(403, "Password hints are turned off on this site.")
    user = session.get(User, username)
    if not user or time.time() - _last_fail.get(username, 0) > HINT_WINDOW:
        raise HTTPException(403, "Try signing in first. The hint is only offered after a wrong password.")
    audit.append(session, user.username, user.role, "PASSWORD_HINT_SHOWN", None, {})
    session.commit()
    return {"password": os.getenv("DEMO_PASSWORD", "sentinel-demo")}


def current_user(cred: HTTPAuthorizationCredentials = Depends(bearer)) -> dict:
    if not cred:
        raise HTTPException(401, "Sign in to continue.")
    try:
        data = jwt.decode(cred.credentials, SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Your session has expired. Sign in again.")
    return {"username": data["sub"], "role": data["role"]}


def require_supervisor(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "supervisor":
        raise HTTPException(403, "Only a supervisor can do this.")
    return user

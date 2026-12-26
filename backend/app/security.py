import base64
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import secrets
import threading
import time
from typing import Optional

import bcrypt
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app import models


bearer_scheme = HTTPBearer(auto_error=False)


def _password_digest(password: str) -> bytes:
    """Pre-hash passwords with SHA-256 so arbitrary-length passwords never exceed bcrypt's 72-byte cap."""
    return hashlib.sha256(password.encode("utf-8")).hexdigest().encode("utf-8")


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_password_digest(password), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(_password_digest(password), password_hash.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user_id: str, role: str, expires_minutes: Optional[int] = None) -> str:
    expire_delta = timedelta(minutes=expires_minutes or settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + expire_delta).timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")


def decode_access_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired") from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token") from exc


def _get_fernet() -> Fernet:
    digest = hashlib.sha256(settings.SECRET_KEY.encode("utf-8")).digest()
    key = base64.urlsafe_b64encode(digest)
    return Fernet(key)


def encrypt_secret(value: str) -> str:
    if not value:
        return ""
    return _get_fernet().encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_secret(token: str) -> str:
    if not token:
        return ""
    try:
        return _get_fernet().decrypt(token.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return ""


def mask_secret(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 8:
        return "*" * len(value)
    return f"{value[:4]}...{value[-4:]}"


def generate_api_key() -> tuple[str, str, str]:
    raw_secret = secrets.token_urlsafe(32)
    raw_key = f"nx_{raw_secret}"
    prefix = raw_key[:12]
    key_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
    return raw_key, prefix, key_hash


def hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def sanitize_filename(filename: str) -> str:
    name = Path(filename).name
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    return name[:180] or "file"


def safe_resolve_path(base_dir: Path, target_path: Path) -> Path:
    resolved_base = base_dir.resolve()
    resolved_target = target_path.resolve()
    if resolved_base != resolved_target and resolved_base not in resolved_target.parents:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid file path")
    return resolved_target


def get_system_setting(db: Session, key: str, default=None):
    row = db.query(models.SystemSetting).filter(models.SystemSetting.key == key).first()
    if not row:
        return default
    try:
        val = json.loads(row.value_json)
    except Exception:
        val = row.value_json
    if row.is_secret and isinstance(val, str):
        return decrypt_secret(val)
    return val


def set_system_setting(db: Session, key: str, value, is_secret: bool = False) -> None:
    stored = encrypt_secret(str(value)) if is_secret else value
    row = db.query(models.SystemSetting).filter(models.SystemSetting.key == key).first()
    now = datetime.now(timezone.utc)
    if row:
        row.value_json = json.dumps(stored)
        row.is_secret = is_secret
        row.updated_at = now
    else:
        db.add(
            models.SystemSetting(
                key=key,
                value_json=json.dumps(stored),
                is_secret=is_secret,
                updated_at=now,
            )
        )
    db.commit()


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(self, identifier: str, limit_per_minute: int) -> tuple[bool, int]:
        now = time.time()
        window_start = now - 60.0
        with self._lock:
            q = self._buckets[identifier]
            while q and q[0] < window_start:
                q.popleft()
            if len(q) >= limit_per_minute:
                return False, 0
            q.append(now)
            remaining = max(0, limit_per_minute - len(q))
            return True, remaining


rate_limiter = SlidingWindowRateLimiter()


def enforce_rate_limit(request: Request, db: Session, subject_key: str) -> None:
    limit = get_system_setting(db, "rate_limit_per_minute", settings.RATE_LIMIT_PER_MINUTE)
    try:
        limit_int = max(1, int(limit))
    except Exception:
        limit_int = settings.RATE_LIMIT_PER_MINUTE
    client_ip = request.client.host if request.client else "unknown"
    allowed, _ = rate_limiter.check(f"{subject_key}:{client_ip}", limit_int)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please slow down and try again shortly.",
        )


def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    token_param: Optional[str] = None,
    db: Session = Depends(get_db),
) -> models.User:
    raw_token = credentials.credentials if credentials else token_param
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    payload = decode_access_token(raw_token)
    user_id = payload.get("sub")
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive or not found")
    enforce_rate_limit(request, db, f"user:{user.id}")
    return user


def get_current_admin(user: models.User = Depends(get_current_user)) -> models.User:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrator access required")
    return user


def get_external_api_user(
    request: Request,
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> tuple[models.User, str]:
    raw_key = x_api_key
    if not raw_key and credentials and credentials.credentials.startswith("nx_"):
        raw_key = credentials.credentials

    if raw_key:
        hashed = hash_api_key(raw_key)
        api_key = (
            db.query(models.ApiKey)
            .filter(models.ApiKey.key_hash == hashed, models.ApiKey.is_active.is_(True))
            .first()
        )
        if not api_key:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or revoked API key")
        user = db.query(models.User).filter(models.User.id == api_key.user_id, models.User.is_active.is_(True)).first()
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Owner account disabled")
        api_key.last_used_at = datetime.now(timezone.utc)
        db.commit()
        enforce_rate_limit(request, db, f"apikey:{api_key.id}")
        return user, api_key.scopes

    if credentials:
        payload = decode_access_token(credentials.credentials)
        user = db.query(models.User).filter(models.User.id == payload.get("sub"), models.User.is_active.is_(True)).first()
        if user:
            enforce_rate_limit(request, db, f"user:{user.id}")
            return user, "chat,rag,models"

    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Provide a valid X-API-Key or Bearer token")

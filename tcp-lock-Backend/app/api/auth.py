from datetime import UTC, datetime, timedelta
from hashlib import sha256
from os import environ
from secrets import token_urlsafe
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pwdlib import PasswordHash
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.schema import Admin, AdminSession, AuditLog

router = APIRouter(prefix="/auth", tags=["auth"])
Db = Annotated[Session, Depends(get_db)]
COOKIE = "tcp_lock_session"
SESSION_TTL = timedelta(hours=8)
passwords = PasswordHash.recommended()
dummy_hash = passwords.hash(token_urlsafe(32))


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: SecretStr = Field(min_length=1, max_length=256)


def digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def normalize_username(username: str) -> str:
    return username.strip().lower()


def current_admin(db: Db, token: Annotated[str | None, Cookie(alias=COOKIE)] = None) -> Admin:
    if not token or len(token) != 43:
        raise HTTPException(401, "Vui lòng đăng nhập.")
    now = datetime.now(UTC)
    admin = db.scalar(
        select(Admin)
        .join(AdminSession)
        .where(
            AdminSession.digest == digest(token),
            AdminSession.expires_at > now,
            Admin.active.is_(True),
        )
    )
    if admin is None:
        raise HTTPException(401, "Phiên đăng nhập đã hết hạn.")
    return admin


CurrentAdmin = Annotated[Admin, Depends(current_admin)]


def verify_admin_password(db, admin, password, now, *, reauthenticate=False):
    if admin and admin.locked_until and admin.locked_until > now:
        raise HTTPException(429, "Tạm khóa đăng nhập. Thử lại sau 5 phút.")
    valid, upgraded_hash = passwords.verify_and_update(
        password,
        admin.password_hash if admin else dummy_hash,
    )
    if not valid or admin is None or not admin.active:
        if admin and admin.active:
            if admin.locked_until:
                admin.failed_attempts = 0
                admin.locked_until = None
            admin.failed_attempts += 1
            if admin.failed_attempts >= 8:
                admin.locked_until = now + timedelta(minutes=5)
            db.commit()
        if reauthenticate:
            raise HTTPException(403, "Mật khẩu xác thực lại không đúng. Thay đổi chưa được gửi.")
        raise HTTPException(401, "Tên đăng nhập hoặc mật khẩu không đúng.")
    if upgraded_hash:
        admin.password_hash = upgraded_hash
    admin.failed_attempts = 0
    admin.locked_until = None


@router.post("/login")
def login(
    payload: Credentials,
    db: Db,
    response: Response,
    token: Annotated[str | None, Cookie(alias=COOKIE)] = None,
):
    admin = db.scalar(
        select(Admin).where(Admin.username == normalize_username(payload.username)).with_for_update()
    )
    now = datetime.now(UTC)
    verify_admin_password(db, admin, payload.password.get_secret_value(), now)
    db.execute(delete(AdminSession).where(AdminSession.expires_at <= now))
    if token and len(token) == 43:
        db.execute(delete(AdminSession).where(AdminSession.digest == digest(token)))
    new_token = token_urlsafe(32)
    db.add(AdminSession(digest=digest(new_token), admin_id=admin.id, expires_at=now + SESSION_TTL))
    db.add(AuditLog(admin_id=admin.id, action="ADMIN_LOGIN", target=admin.username))
    username = admin.username
    db.commit()
    response.set_cookie(
        COOKIE,
        new_token,
        max_age=int(SESSION_TTL.total_seconds()),
        path="/api",
        httponly=True,
        samesite="strict",
        secure=environ.get("APP_ENV") not in {"development", "test"},
    )
    return {"username": username}


@router.get("/me")
def me(admin: CurrentAdmin):
    return {"username": admin.username}


@router.post("/logout", status_code=204)
def logout(db: Db, response: Response, token: Annotated[str | None, Cookie(alias=COOKIE)] = None):
    if token and len(token) == 43:
        db.execute(delete(AdminSession).where(AdminSession.digest == digest(token)))
        db.commit()
    response.delete_cookie(
        COOKIE,
        path="/api",
        httponly=True,
        samesite="strict",
        secure=environ.get("APP_ENV") not in {"development", "test"},
    )

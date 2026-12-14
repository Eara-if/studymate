"""Email sign-in for the learning space. The demo token flow stays separate."""
import os
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from secrets import token_urlsafe
from threading import Lock
from time import monotonic
from typing import Literal
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field, SecretStr
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from .access import DB, token_digest
from .models import Account, EmailLink, LoginSession, User
from .seed import ensure_practice, issue_session

router = APIRouter(prefix="/api/accounts", tags=["accounts"])
hasher = PasswordHasher()
dummy = hasher.hash(token_urlsafe())
attempts: dict[tuple, list[float]] = {}
lock = Lock()


def limit(action, value, count):
    # Single-process demo. Shared deployments also need a rate limit at the gateway.
    now = monotonic()
    key = (action, token_digest(value))
    with lock:
        if len(attempts) > 1000:
            for old in list(attempts):
                if attempts[old][-1] <= now - 900:
                    del attempts[old]
        recent = [t for t in attempts.get(key, []) if t > now - 900]
        if len(recent) >= count:
            raise HTTPException(429, "尝试次数过多，请在 15 分钟后再试。")
        attempts[key] = recent + [now]


class Address(BaseModel):
    email: EmailStr


class LinkRequest(Address):
    purpose: Literal["register", "reset"]


class Login(Address):
    password: SecretStr = Field(min_length=1, max_length=256)


class Verify(BaseModel):
    code: SecretStr = Field(min_length=32, max_length=128)
    password: SecretStr = Field(min_length=15, max_length=256)


def deliver(address, purpose, code):
    base = os.environ.get("STUDYMATE_WEB_URL", "http://localhost:5173").rstrip("/")
    url = f"{base}/#{purpose}={code}"
    if os.getenv("STUDYMATE_LOCAL_MAIL") == "1":
        # Local opt-in only. Never send the link in the browser response or logs.
        root = Path(os.getenv("STUDYMATE_MAIL_DIR", Path.home() / ".studymate-mail"))
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (root / (uuid4().hex + ".txt")).open("x", encoding="utf8") as file:
            file.write(f"{address}\n{url}\n")
        return
    subject = "验证邮箱" if purpose == "register" else "重置密码"
    message = EmailMessage()
    message["Subject"] = f"StudyMate · {subject}"
    message["To"] = address
    message["From"] = os.environ["STUDYMATE_SMTP_FROM"]
    message.set_content(f"请打开以下链接{subject}，15 分钟内有效，仅可使用一次。\n{url}\n若非本人操作，请忽略本邮件。")
    with smtplib.SMTP_SSL(os.environ["STUDYMATE_SMTP_HOST"], 465,
                          context=ssl.create_default_context(), timeout=10) as smtp:
        smtp.login(os.environ["STUDYMATE_SMTP_USER"], os.environ["STUDYMATE_SMTP_PASSWORD"])
        smtp.send_message(message)


@router.post("/links")
def email_link(body: LinkRequest, db: DB, request: Request):
    address = body.email.lower()
    limit("sender", request.client.host, 30)
    limit("link", address, 5)
    local = os.getenv("STUDYMATE_LOCAL_MAIL") == "1"
    if not local and not all(os.getenv("STUDYMATE_" + key) for key in
                             ["WEB_URL", "SMTP_FROM", "SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"]):
        raise HTTPException(503, "邮件服务尚未配置，请联系项目管理员或使用演示会话。")
    account = db.scalar(select(Account).where(Account.email == address))
    if (body.purpose == "register") == (account is None):
        token = token_urlsafe(32)
        now = datetime.now(timezone.utc)
        db.execute(delete(EmailLink).where((EmailLink.email == address) | (EmailLink.expires_at <= now)))
        db.add(EmailLink(digest=token_digest(token), email=address, purpose=body.purpose,
                         expires_at=now + timedelta(minutes=15)))
        try:
            db.flush()
            deliver(address, body.purpose, token)
            db.commit()
        except (OSError, smtplib.SMTPException):
            db.rollback()
            raise HTTPException(503, "邮件发送失败，请稍后重试。") from None
    return {"local": local}


def start(db, request, response, user_id):
    token = issue_session(db, user_id)
    db.commit()
    response.set_cookie("session", token, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https" or os.getenv("STUDYMATE_WEB_URL","").startswith("https://"))
    return {"userId": user_id}


@router.post("/verify")
def finish(body: Verify, request: Request, response: Response, db: DB):
    limit("verify", request.client.host, 30)
    invalid = HTTPException(400, "链接无效或已过期，请重新申请。")
    digest = token_digest(body.code.get_secret_value())
    link = db.execute(delete(EmailLink).where(
        EmailLink.digest == digest, EmailLink.expires_at > datetime.now(timezone.utc)
    ).returning(EmailLink.email, EmailLink.purpose)).first()
    if not link:
        raise invalid
    account = db.scalar(select(Account).where(Account.email == link.email).with_for_update())
    secret = hasher.hash(body.password.get_secret_value())
    if link.purpose == "register" and account is None:
        user_id = uuid4().hex
        db.add(User(id=user_id))
        db.flush()
        db.add(Account(user_id=user_id, email=link.email, password_hash=secret))
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            raise invalid from None
        ensure_practice(db, user_id)
    elif link.purpose == "reset" and account is not None:
        user_id = account.user_id
        account.password_hash = secret
        db.execute(delete(LoginSession).where(LoginSession.user_id == user_id))
    else:
        raise invalid
    db.execute(delete(EmailLink).where(EmailLink.email == link.email))
    return start(db, request, response, user_id)


@router.post("/login")
def login(body: Login, db: DB, request: Request, response: Response):
    address = body.email.lower()
    limit("client", request.client.host, 60)
    limit("login", address, 10)
    account = db.scalar(select(Account).where(Account.email == address).with_for_update())
    try:
        hasher.verify(account.password_hash if account else dummy, body.password.get_secret_value())
    except VerifyMismatchError:
        raise HTTPException(401, "邮箱或密码有误，请重新输入。") from None
    if not account:
        raise HTTPException(401, "邮箱或密码有误，请重新输入。")
    return start(db, request, response, account.user_id)

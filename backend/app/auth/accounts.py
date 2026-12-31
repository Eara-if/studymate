"""Username accounts and optional verified campus email."""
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
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from .access import DB, CurrentUser, token_digest, public_mode
from ..models import Account, EmailLink, LoginSession, User
from ..seed import ensure_practice, issue_session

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


class Login(BaseModel):
    email: EmailStr | None = None
    username: str | None = Field(default=None, max_length=32)
    password: SecretStr = Field(min_length=1, max_length=256)


class Verify(BaseModel):
    code: SecretStr = Field(min_length=32, max_length=128)
    password: SecretStr = Field(min_length=15, max_length=256)


def deliver(address, purpose, code):
    base = os.environ.get("STUDYMATE_WEB_URL", "http://localhost:5173").rstrip("/")
    url = f"{base}/#{purpose}={code}"
    if mail_mode() == "local":
        # Local opt-in only. Never send the link in the browser response or logs.
        root = Path(os.getenv("STUDYMATE_MAIL_DIR", Path.home() / ".studymate-mail"))
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (root / (uuid4().hex + ".txt")).open("x", encoding="utf8") as file:
            file.write(f"{address}\n{url}\n")
        return
    subject = "验证邮箱" if purpose in ("register", "bind") else "重置密码"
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
    return send_link(body.email.lower(), body.purpose, db, request)


def send_link(address, purpose, db, request, user=None):
    limit("sender", request.client.host, 30)
    limit("link", address, 5)
    local = mail_mode() == "local"
    if mail_mode() == "off":
        raise HTTPException(503, "邮件服务尚未配置，请使用用户名注册。")
    if purpose != "reset" and not local and not address.endswith("@tongji.edu.cn"):
        raise HTTPException(422, "仅支持同济校园邮箱 @tongji.edu.cn。")
    account = db.scalar(select(Account).where(Account.email == address))
    if (purpose in ("register", "bind")) == (account is None):
        token = token_urlsafe(32)
        now = datetime.now(timezone.utc)
        db.execute(delete(EmailLink).where((EmailLink.email == address) | (EmailLink.expires_at <= now)))
        db.add(EmailLink(digest=token_digest(user + ":" + token if user else token), email=address, purpose=purpose,
                         expires_at=now + timedelta(minutes=15)))
        try:
            db.flush()
            deliver(address, purpose, token)
            db.commit()
        except (OSError, smtplib.SMTPException):
            db.rollback()
            raise HTTPException(503, "邮件发送失败，请稍后重试。") from None
    return {"local": local}


def start(db, request, response, user_id):
    token = issue_session(db, user_id)
    db.commit()
    response.set_cookie("session", token, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https" or public_mode())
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
        account.recovery_digest = None
        db.execute(delete(LoginSession).where(LoginSession.user_id == user_id))
    else:
        raise invalid
    db.execute(delete(EmailLink).where(EmailLink.email == link.email))
    return start(db, request, response, user_id)


@router.post("/login")
def login(body: Login, db: DB, request: Request, response: Response):
    if bool(body.username) == bool(body.email):
        raise HTTPException(422, "请填写用户名或邮箱。")
    address = (body.email or body.username).lower()
    limit("client", request.client.host, 60)
    limit("login", address, 10)
    key = Account.email if body.email else Account.username
    account = db.scalar(select(Account).where(key == address).with_for_update())
    try:
        hasher.verify(account.password_hash if account else dummy, body.password.get_secret_value())
    except VerifyMismatchError:
        raise HTTPException(401, "账号或密码有误，请重新输入。") from None
    if not account:
        raise HTTPException(401, "账号或密码有误，请重新输入。")
    return start(db, request, response, account.user_id)


class BindCode(BaseModel):
    code: SecretStr = Field(min_length=32, max_length=128)


class Credentials(BaseModel):
    username: str = Field(pattern=r"^[A-Za-z0-9_]{3,32}$")
    password: SecretStr = Field(min_length=15, max_length=256)


class Registration(Credentials):
    nickname: str = Field(min_length=1, max_length=32)


class Recovery(Credentials):
    recoveryCode: SecretStr = Field(min_length=20, max_length=128)


class Profile(BaseModel):
    nickname: str = Field(min_length=1, max_length=32)
    school: str = Field(max_length=64, default="")
    major: str = Field(max_length=64, default="")
    grade: str = Field(max_length=32, default="")
    practiceCount: int = Field(ge=1, le=100, default=15)


class ChangeSecret(BaseModel):
    password: SecretStr = Field(min_length=1, max_length=256)
    newPassword: SecretStr | None = Field(default=None, min_length=15, max_length=256)


def mail_mode():
    if os.getenv("STUDYMATE_LOCAL_MAIL") == "1" and not public_mode():
        return "local"
    if all(os.getenv("STUDYMATE_" + key) for key in
           ["WEB_URL", "SMTP_FROM", "SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"]):
        return "campus"
    return "off"


@router.get("/options")
def options():
    return {"email": mail_mode(), "demo": not public_mode()}


def validate_name(value):
    if not value.strip():
        raise HTTPException(422, "请填写昵称。")
    return value.strip()


def rotate(account, response):
    response.headers["Cache-Control"] = "no-store"
    code = token_urlsafe(24)
    account.recovery_digest = token_digest(code)
    return code


@router.post("/register", status_code=201)
def register(body: Registration, db: DB, request: Request, response: Response):
    limit("registration", request.client.host, 20)
    name = validate_name(body.nickname)
    user_id = uuid4().hex
    account = Account(user_id=user_id, username=body.username.lower(), nickname=name,
                      password_hash=hasher.hash(body.password.get_secret_value()))
    code = rotate(account, response)
    db.add(User(id=user_id))
    db.flush()
    db.add(account)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "用户名已被使用，请换一个。") from None
    ensure_practice(db, user_id)
    return {**start(db, request, response, user_id), "recoveryCode": code}


def revoke(db, account):
    db.execute(delete(LoginSession).where(LoginSession.user_id == account.user_id))
    if account.email:
        db.execute(delete(EmailLink).where(EmailLink.email == account.email))


@router.post("/recover")
def recover(body: Recovery, db: DB, request: Request, response: Response):
    username = body.username.lower()
    limit("recover-client", request.client.host, 30)
    limit("recover", username, 6)
    digest = token_digest(body.recoveryCode.get_secret_value())
    account = db.scalar(update(Account).where(
        Account.username == username, Account.recovery_digest == digest
    ).values(recovery_digest=None).returning(Account))
    if not account:
        raise HTTPException(400, "用户名或恢复码无效，请核对后重试。")
    account.password_hash = hasher.hash(body.password.get_secret_value())
    revoke(db, account)
    code = rotate(account, response)
    return {**start(db, request, response, account.user_id), "recoveryCode": code}


def member(db, user, lock=False):
    account = db.get(Account, user, with_for_update=lock)
    if not account:
        raise HTTPException(403, "演示账号不支持此操作。")
    return account


@router.get("/profile")
def profile(db: DB, user: CurrentUser, response: Response):
    response.headers["Cache-Control"] = "no-store"
    account = member(db, user)
    return {"username": account.username, "email": account.email,
            "nickname": account.nickname or account.email.split("@")[0],
            **(account.profile or {})}


@router.put("/profile")
def save_profile(body: Profile, db: DB, user: CurrentUser):
    account = member(db, user, True)
    account.nickname = validate_name(body.nickname)
    account.profile = body.model_dump(exclude={"nickname"})
    db.commit()
    return {"saved": True}


@router.post("/security")
def change_secret(body: ChangeSecret, db: DB, user: CurrentUser, request: Request, response: Response):
    limit("change", user, 10)
    account = member(db, user, True)
    try:
        hasher.verify(account.password_hash, body.password.get_secret_value())
    except VerifyMismatchError:
        raise HTTPException(403, "当前密码不正确。") from None
    if body.newPassword:
        account.password_hash = hasher.hash(body.newPassword.get_secret_value())
    elif not account.username:
        raise HTTPException(422, "邮箱账号请通过邮件找回密码。")
    revoke(db, account)
    code = rotate(account, response) if account.username else None
    return {**start(db, request, response, user), "recoveryCode": code}


@router.get("/sessions")
def sessions(db: DB, user: CurrentUser, request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    current = token_digest(request.cookies["session"])
    return [{"current": row.digest == current, "expires": row.expires_at.replace(tzinfo=timezone.utc)
             if row.expires_at.tzinfo is None else row.expires_at} for row in db.scalars(
        select(LoginSession).where(LoginSession.user_id == user,
                                   LoginSession.expires_at > datetime.now(timezone.utc)))]


@router.delete("/sessions/others")
def revoke_others(db: DB, user: CurrentUser, request: Request):
    db.execute(delete(LoginSession).where(LoginSession.user_id == user,
                                          LoginSession.digest != token_digest(request.cookies["session"])))
    db.commit()
    return {"saved": True}


class Bind(Address):
    password: SecretStr = Field(min_length=1, max_length=256)


@router.post("/bind")
def bind(body: Bind, db: DB, user: CurrentUser, request: Request):
    account = member(db, user, True)
    limit("bind", user, 6)
    if account.email:
        raise HTTPException(409, "账号已有邮箱。")
    try:
        hasher.verify(account.password_hash, body.password.get_secret_value())
    except VerifyMismatchError:
        raise HTTPException(403, "当前密码不正确。") from None
    return send_link(body.email.lower(), "bind", db, request, user)


@router.post("/bind/verify")
def verify_bind(body: BindCode, db: DB, user: CurrentUser):
    account = member(db, user, True)
    digest = token_digest(user + ":" + body.code.get_secret_value())
    address = db.scalar(delete(EmailLink).where(EmailLink.digest == digest,
        EmailLink.purpose == "bind", EmailLink.expires_at > datetime.now(timezone.utc)).returning(EmailLink.email))
    if account.email or not address:
        raise HTTPException(400, "链接失效，请使用申请绑定的账号重新操作。")
    account.email = address
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "该邮箱已绑定其他账号。") from None
    return {"saved": True}

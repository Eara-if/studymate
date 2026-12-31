from uuid import uuid4

from fastapi import APIRouter, Cookie, HTTPException, Response
from pydantic import BaseModel, Field, StringConstraints
from typing import Annotated
from sqlalchemy import select

from ..auth.access import CurrentUser, DB, accessible_course, course_summary, token_digest, public_mode
from ..models import Account, Course, Enrollment, LoginSession, User

router = APIRouter(prefix="/api", tags=["catalog"])


class SessionInput(BaseModel):
    token: str = Field(min_length=16, max_length=256)


@router.post("/session")
def sign_in(body: SessionInput, db: DB, response: Response):
    if public_mode():
        raise HTTPException(404, "演示登录已关闭。")
    from ..auth.access import current_user
    user = current_user(db, body.token)
    response.set_cookie("session", body.token, httponly=True, samesite="strict")
    return {"userId": user}


@router.get("/session")
def identity(user: CurrentUser, db: DB):
    account = db.get(Account, user)
    return {"userId": user, "displayName": (account.nickname or account.email.split("@")[0]) if account else user,
            "demo": not account, "practiceCount": (account.profile or {}).get("practiceCount", 15) if account else 15}


@router.delete("/session")
def sign_out(db: DB, response: Response, session: str | None = Cookie(default=None)):
    if session and (record := db.get(LoginSession, token_digest(session))):
        db.delete(record)
        db.commit()
    response.delete_cookie("session")
    return {"signedOut": True}


class CourseInput(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


def check_name(db, user, title, exclude=None):
    db.get(User, user, with_for_update=True)
    titles = db.scalars(select(Course.title).where(
        Course.owner_id == user, Course.archived.is_(False), Course.id != exclude))
    if any(name.casefold() == title.casefold() for name in titles):
        raise HTTPException(409, "已有同名个人课程，请更换名称。")


@router.post("/courses", status_code=201)
def create(body: CourseInput, db: DB, user: CurrentUser):
    check_name(db, user, body.title)
    course = Course(id=uuid4().hex, title=body.title, owner_id=user)
    db.add(course)
    db.commit()
    return course_summary(course)


def personal_course(db, user, course_id):
    course = accessible_course(db, user, course_id)
    if course.owner_id != user:
        raise HTTPException(403, "预置课程仅可选用或移除。")
    return course


@router.patch("/courses/{course_id}")
def rename(course_id: str, body: CourseInput, db: DB, user: CurrentUser):
    check_name(db, user, body.title, course_id)
    course = personal_course(db, user, course_id)
    course.title = body.title
    db.commit()
    return course_summary(course)


@router.delete("/courses/{course_id}")
def archive(course_id: str, db: DB, user: CurrentUser):
    # Keep historical references intact. All read paths use accessible_course.
    course = personal_course(db, user, course_id)
    course.archived = True
    db.commit()
    return {"archived": True}


@router.put("/courses/{course_id}/selection")
def select_course(course_id: str, selected: bool, db: DB, user: CurrentUser):
    db.get(User, user, with_for_update=True)
    if accessible_course(db, user, course_id).owner_id:
        raise HTTPException(400, "个人课程自动加入。")
    item = db.get(Enrollment, (user, course_id))
    if selected and not item:
        db.add(Enrollment(user_id=user, course_id=course_id))
    elif not selected and item:
        db.delete(item)
    db.commit()
    return {"selected": selected}

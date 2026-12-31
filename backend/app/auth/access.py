import os
from datetime import datetime, timezone
from hashlib import sha256
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import database
from ..models import Course, Enrollment, LoginSession, Material

router = APIRouter(prefix="/api", tags=["access"])
DB = Annotated[Session, Depends(database)]


def public_mode():
    return os.getenv("STUDYMATE_PUBLIC") == "1" or os.getenv("STUDYMATE_WEB_URL", "").startswith("https://")


def token_digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def current_user(db: DB, session: Annotated[str | None, Cookie()] = None) -> str:
    if session:
        user_id = db.scalar(select(LoginSession.user_id).where(
            LoginSession.digest == token_digest(session),
            LoginSession.expires_at > datetime.now(timezone.utc),
        ))
        if user_id:
            return user_id
    raise HTTPException(401, "Session required")


CurrentUser = Annotated[str, Depends(current_user)]


def accessible_course(db: Session, user: str, course_id: str) -> Course:
    course = db.get(Course, course_id)
    if course is None or course.archived or course.owner_id not in (None, user):
        raise HTTPException(404, "Course not found")
    return course


def course_summary(course: Course) -> dict:
    return {"courseId": course.id, "title": course.title, "personal": course.owner_id is not None}


@router.get("/courses")
def courses(db: DB, user: CurrentUser):
    selections = set(db.scalars(select(Enrollment.course_id).where(Enrollment.user_id == user)))
    return [{**course_summary(course), "selected": bool(course.owner_id) or course.id in selections}
            for course in db.scalars(
        select(Course).where(Course.archived.is_(False), or_(Course.owner_id.is_(None), Course.owner_id == user)).order_by(Course.id)
    )]


@router.get("/courses/{course_id}")
def read_course(course_id: str, db: DB, user: CurrentUser):
    return course_summary(accessible_course(db, user, course_id))


@router.get("/courses/{course_id}/materials/{material_id}/file")
def read_file(course_id: str, material_id: str, db: DB, user: CurrentUser):
    accessible_course(db, user, course_id)
    material = db.get(Material, material_id)
    if material is None or material.course_id != course_id or material.owner_id != user:
        raise HTTPException(404, "File not found")
    return Response(material.content, media_type="text/plain", headers={"Cache-Control": "private, no-store"})

from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, func

from ..access import CurrentUser, DB
from ..models import CommunityProfile, Contribution, Discussion, FeedbackFlag, User

router = APIRouter(prefix="/api/community", tags=["community"])


class Preferences(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    nickname: str = Field(min_length=1, max_length=30)
    share: bool
    comment: bool
    ranking: bool


class Note(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=600)
    parentId: str | None = None
    licensed: bool = False
    submissionId: str = Field(min_length=1, max_length=64)


def profile_for(db, user, *, write=False):
    if write:
        db.get(User, user, with_for_update=True)
    profile = db.get(CommunityProfile, user)
    if not profile or not profile.enabled:
        raise HTTPException(403, "请先开启社群。")
    return profile


def record(db, item, delta):
    if db.get(Contribution, (item.id, delta)) is None:
        db.add(Contribution(post_id=item.id, delta=delta, user_id=item.user_id,
                            created_at=datetime.now(timezone.utc)))


def withdraw(db, item):
    if item.status == "published" and not item.parent_id:
        record(db, item, -1)
    item.status = "withdrawn"


def moderate(db, post_id, decision):
    item = db.get(Discussion, post_id, with_for_update=True)
    if not item:
        raise ValueError("No such post")
    if decision == "withdraw":
        withdraw(db, item)
    elif item.status == "submitted":
        owner = profile_for(db, item.user_id)
        if not owner.share:
            raise ValueError("Sharing disabled")
        if decision == "approve":
            item.status = "published"
            record(db, item, 1)
        elif decision == "reject":
            item.status = "rejected"


@router.get("")
def dashboard(db: DB, user: CurrentUser):
    profile = db.get(CommunityProfile, user)
    if not profile or not profile.enabled:
        return {"enabled": False, "posts": []}
    flags = set(db.scalars(select(FeedbackFlag.post_id).where(FeedbackFlag.user_id == user)))
    rows = db.scalars(select(Discussion).where(
        (Discussion.user_id == user) | (Discussion.status == "published")
    ).order_by(Discussion.created_at.desc())).all()
    visible = {item.id for item in rows if not item.parent_id and item.status == "published"}
    posts = [
        {"id": item.id, "parentId": item.parent_id, "own": item.user_id == user,
         "nickname": item.nickname, "text": item.text, "status": item.status}
        for item in rows if item.id not in flags and
        (not item.parent_id or (item.parent_id in visible and item.parent_id not in flags
                                and item.status == "published"))
    ]
    total = db.scalar(select(func.sum(Contribution.delta)).where(Contribution.user_id == user))
    return {"enabled": True, "nickname": profile.nickname, "share": profile.share,
            "comment": profile.comment, "ranking": profile.ranking, "posts": posts,
            "points": total or 0}


@router.put("/preferences")
def save(body: Preferences, db: DB, user: CurrentUser):
    db.get(User, user, with_for_update=True)
    db.merge(CommunityProfile(user_id=user, enabled=True, **body.model_dump()))
    if not body.share:
        for post in db.scalars(select(Discussion).where(
                Discussion.user_id == user, Discussion.status == "submitted").with_for_update()):
            withdraw(db, post)
    db.commit()
    return {"saved": True}


@router.post("/posts", status_code=201)
def post(body: Note, db: DB, user: CurrentUser):
    profile = profile_for(db, user, write=True)
    if body.parentId is not None:
        if not profile.comment:
            raise HTTPException(403, "请先授权评论。")
        parent = db.get(Discussion, body.parentId, with_for_update=True)
        if not parent or parent.parent_id or parent.status != "published":
            raise HTTPException(404, "该分享已不可访问。")
    elif not profile.share or not body.licensed:
        raise HTTPException(403, "请开启分享并确认许可。")
    item = db.scalar(select(Discussion).where(
        Discussion.user_id == user, Discussion.submission_id == body.submissionId))
    if item:
        if item.text != body.text or item.parent_id != body.parentId:
            raise HTTPException(409, "这次提交的内容已变化，请刷新。")
        return {"id": item.id}
    item = Discussion(id=uuid4().hex, user_id=user, submission_id=body.submissionId,
                      text=body.text, nickname=profile.nickname, parent_id=body.parentId,
                      licensed=body.licensed, created_at=datetime.now(timezone.utc),
                      status="published" if body.parentId else "submitted")
    db.add(item)
    db.commit()
    return {"id": item.id}


@router.delete("/posts/{post_id}")
def remove(post_id: str, db: DB, user: CurrentUser):
    profile_for(db, user, write=True)
    item = db.get(Discussion, post_id, with_for_update=True)
    if not item or item.user_id != user:
        raise HTTPException(404, "未找到自己的记录。")
    withdraw(db, item)
    db.commit()
    return {"withdrawn": True}


@router.post("/posts/{post_id}/report")
def report(post_id: str, db: DB, user: CurrentUser):
    profile_for(db, user, write=True)
    item = db.get(Discussion, post_id)
    if not item or item.status != "published" or item.user_id == user:
        raise HTTPException(404, "未找到可举报的内容。")
    db.merge(FeedbackFlag(post_id=post_id, user_id=user))
    db.commit()
    return {"hidden": True}


@router.delete("")
def exit_community(db: DB, user: CurrentUser, keep: bool = False):
    profile = profile_for(db, user, write=True)
    profile.enabled = profile.share = profile.comment = profile.ranking = False
    for item in db.scalars(select(Discussion).where(Discussion.user_id == user).with_for_update()):
        if not keep or item.status == "submitted":
            withdraw(db, item)
    db.commit()
    return {"enabled": False}

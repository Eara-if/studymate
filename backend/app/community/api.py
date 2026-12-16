from datetime import datetime, timezone
from typing import Literal
from urllib.parse import quote
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select, func, update

from ..access import CurrentUser, DB
from ..models import (Circle, CircleMember, CommunityFile, CommunityProfile, CommunityReview, CommunityReviewer,
                      Contribution, Course, Discussion, Enrollment, FeedbackFlag, User)
from .resources import parse_upload, snapshot
from .questions import prepare_card, public_card, public_visible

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
    if item.status == "published" and not item.parent_id and db.get(Contribution, (item.id, 1)):
        record(db, item, -1)
    item.status = "withdrawn"
    db.execute(delete(CommunityFile).where(CommunityFile.post_id == item.id))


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
            db.execute(delete(CommunityFile).where(CommunityFile.post_id == item.id))


def selected_courses(user):
    return select(Course.id).join(Enrollment).where(
        Enrollment.user_id == user, Course.archived.is_(False), Course.owner_id.is_(None))


def can_read(db, user, item):
    if not item or item.status != "published" or db.get(FeedbackFlag, (item.id, user)):
        return False
    if item.course_id and not db.scalar(selected_courses(user).where(Course.id == item.course_id)):
        return False
    if item.circle_id and not is_member(db, user, item.circle_id):
        return False
    return not item.parent_id or can_read(db, user, db.get(Discussion, item.parent_id))


def is_member(db, user, circle_id):
    member = db.get(CircleMember, (circle_id, user))
    if not member or member.status != "active":
        return False
    group = db.get(Circle, circle_id)
    return bool(group and db.get(CommunityProfile, group.owner_id).enabled)


def manages(db, user, cid):
    if not cid:
        return False
    circle = db.get(Circle, cid)
    return bool(circle and circle.owner_id == user and is_member(db, user, cid))


def render_posts(db, rows, user, *, reviewing=False):
    courses = dict(db.execute(select(Course.id, Course.title).where(Course.owner_id.is_(None))).all())
    files = {}
    reports = {}
    disputed = set()
    if rows:
        disputed = set(db.scalars(pending_flags().where(FeedbackFlag.post_id.in_([r.id for r in rows]))))
    if reviewing and rows:
        for flag in db.scalars(select(FeedbackFlag).where(FeedbackFlag.resolved.is_(False),
                FeedbackFlag.post_id.in_([r.id for r in rows]))):
            reports.setdefault(flag.post_id, []).append(flag.reason or "内容举报")
    if rows:
        for file in db.scalars(select(CommunityFile).where(
                CommunityFile.post_id.in_([row.id for row in rows])).order_by(CommunityFile.path)):
            files.setdefault(file.post_id, []).append({"id": file.id, "path": file.path, "size": file.size})
    def details(item):
        info = item.details
        if not reviewing and item.id in disputed and info and info.get("card"):
            return {**info, "card": {"origin": info["card"]["origin"]}}
        return info

    return [
        {"id": item.id, "parentId": item.parent_id, "own": item.user_id == user,
         "nickname": item.nickname, "text": item.text, "status": item.status,
         "title": item.title, "circleId": item.circle_id, "details": details(item),
         "reports": reports.get(item.id, []), "disputed": item.id in disputed,
         "courseId": item.course_id, "course": courses.get(item.course_id),
         "files": files.get(item.id, []), "createdAt": item.created_at,
         "reason": item.review_reason if item.user_id == user else None}
        for item in rows
    ]


@router.get("")
def dashboard(db: DB, user: CurrentUser):
    profile = db.get(CommunityProfile, user)
    reviewer = db.get(CommunityReviewer, user) is not None
    if not profile or not profile.enabled:
        return {"enabled": False, "posts": [], "canReview": reviewer}
    flags = set(db.scalars(select(FeedbackFlag.post_id).where(FeedbackFlag.user_id == user)))
    rows = db.scalars(select(Discussion).where(
        Discussion.circle_id.is_(None),
        (Discussion.user_id == user) | ((Discussion.status == "published") &
        (Discussion.course_id.is_(None) | Discussion.course_id.in_(selected_courses(user))))
    ).order_by(Discussion.created_at.desc())).all()
    visible = {item.id for item in rows if not item.parent_id and item.status == "published"}
    posts = [
        item
        for item in rows if item.id not in flags and
        (not item.parent_id or (item.parent_id in visible and item.parent_id not in flags
                                and item.status == "published"))
    ]
    total = db.scalar(select(func.sum(Contribution.delta)).where(Contribution.user_id == user))
    return {"enabled": True, "nickname": profile.nickname, "share": profile.share,
            "comment": profile.comment, "ranking": profile.ranking, "posts": render_posts(db, posts, user),
            "canReview": reviewer,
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


@router.get("/my-circle-posts")
def contributions(db: DB, user: CurrentUser):
    # Even after a member leaves, they can retract their own contributions.
    profile_for(db, user)
    rows = db.scalars(select(Discussion).where(
        Discussion.user_id == user, Discussion.circle_id.is_not(None),
        Discussion.status != "withdrawn").order_by(Discussion.created_at.desc())).all()
    return [{"id": r.id, "title": r.title or "我的评论", "status": r.status,
             "reason": r.review_reason} for r in rows]


@router.post("/posts", status_code=201)
def post(body: Note, db: DB, user: CurrentUser):
    profile = profile_for(db, user, write=True)
    if body.parentId is not None:
        if not profile.comment:
            raise HTTPException(403, "请先授权评论。")
        parent = db.get(Discussion, body.parentId, with_for_update=True)
        if not can_read(db, user, parent) or parent.parent_id:
            raise HTTPException(404, "该分享已不可访问。")
    elif not profile.share or not body.licensed:
        raise HTTPException(403, "请开启分享并确认许可。")
    item = db.scalar(select(Discussion).where(
        Discussion.user_id == user, Discussion.submission_id == body.submissionId))
    if item:
        if item.fingerprint or item.text != body.text or item.parent_id != body.parentId:
            raise HTTPException(409, "这次提交的内容已变化，请刷新。")
        return {"id": item.id}
    item = Discussion(id=uuid4().hex, user_id=user, submission_id=body.submissionId,
                      text=body.text, nickname=profile.nickname, parent_id=body.parentId,
                      course_id=parent.course_id if body.parentId else None,
                      circle_id=parent.circle_id if body.parentId else None,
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


class Report(BaseModel):
    reason: str = Field(default="", max_length=300, pattern=r"^[^\x00]*$")


@router.post("/posts/{post_id}/report")
def report(post_id: str, db: DB, user: CurrentUser, body: Report | None = None):
    item = db.get(Discussion, post_id, with_for_update=True)
    nominated = public_card(item) and db.get(CommunityReviewer, user)
    if not nominated:
        profile_for(db, user)
    if not item or item.user_id == user or not (nominated or can_read(db, user, item) or public_visible(db, user, item)):
        raise HTTPException(404, "未找到可举报的内容。")
    db.merge(FeedbackFlag(post_id=post_id, user_id=user, reason=body.reason if body else None, resolved=False))
    db.commit()
    return {"hidden": True}


@router.delete("")
def exit_community(db: DB, user: CurrentUser, keep: bool = False):
    profile = profile_for(db, user, write=True)
    profile.enabled = profile.share = profile.comment = profile.ranking = False
    db.execute(update(CircleMember).where(CircleMember.user_id == user, CircleMember.status == "active",
        ~CircleMember.circle_id.in_(select(Circle.id).where(Circle.owner_id == user))).values(status="left"))
    for item in db.scalars(select(Discussion).where(Discussion.user_id == user).with_for_update()):
        if not keep or item.status == "submitted":
            withdraw(db, item)
    db.commit()
    return {"enabled": False}


@router.post("/resources", status_code=201)
async def share(request: Request, db: DB, user: CurrentUser):
    if not profile_for(db, user).share:
        raise HTTPException(403, "请先开启分享。")
    db.rollback()  # Release the connection while receiving files.
    manifest, uploads = await parse_upload(request)
    return await run_in_threadpool(save_resource, db, user, manifest, uploads)


def save_resource(db, user, manifest, uploads):
    cid = manifest.circleId
    if cid and not is_member(db, user, cid):
        raise HTTPException(403, "请先加入学习圈。")
    if not cid and not db.scalar(selected_courses(user).where(Course.id == manifest.courseId)):
        raise HTTPException(403, "请选择已加入的公共课程。")
    files, fingerprint, size = snapshot(db, user, manifest, uploads)
    profile = profile_for(db, user, write=True)
    if cid:
        member = db.get(CircleMember, (cid, user), populate_existing=True, with_for_update=True)
        if not member or member.status != "active":
            raise HTTPException(403, "成员资格已失效。")
        if manifest.category == "PPT分享" and not any(f.path.lower().endswith(".pptx") for f in files):
            raise HTTPException(422, "PPT 分享须附上 PPTX。")
    if not profile.share:
        raise HTTPException(403, "分享授权已关闭。")
    previous = db.scalar(select(Discussion).where(
        Discussion.user_id == user, Discussion.submission_id == manifest.submissionId))
    if previous:
        if previous.fingerprint != fingerprint:
            raise HTTPException(409, "这次提交的内容已变化，请刷新。")
        return {"id": previous.id}
    used = db.scalar(select(func.sum(CommunityFile.size)).join(Discussion).where(Discussion.user_id == user))
    if (used or 0) + size > 50 * 1024 * 1024:
        raise HTTPException(413, "个人共享空间为 50 MB，请先撤回不再需要的分享。")
    post_id = uuid4().hex
    card = prepare_card(db, user, manifest, selected_courses(user)) if manifest.stem else None
    db.add(Discussion(id=post_id, user_id=user, submission_id=manifest.submissionId,
                      title=manifest.title.strip(), text=manifest.description.strip(),
                      nickname=profile.nickname, licensed=True, course_id=manifest.courseId,
                      circle_id=cid, details={"category": manifest.category, "tags": manifest.tags,
                          "allowImport": manifest.allowImport, "allowAI": manifest.allowImport and manifest.allowAI,
                          "card": card
                      } if cid else None,
                      fingerprint=fingerprint, status="submitted" if files or card else "published",
                      created_at=datetime.now(timezone.utc)))
    db.flush()
    for file in files:
        file.post_id = post_id
        db.add(file)
    db.commit()
    return {"id": post_id}


def pending_flags():
    return select(FeedbackFlag.post_id).where(FeedbackFlag.resolved.is_(False))


@router.get("/files/{file_id}")
def download(file_id: str, db: DB, user: CurrentUser):
    file = db.get(CommunityFile, file_id)
    missing = HTTPException(404, "文件不可访问。")
    if not file:
        raise missing
    item = db.get(Discussion, file.post_id)
    if item.status not in ("submitted", "published"):
        raise missing
    reviewing = (db.get(CommunityReviewer, user) or manages(db, user, item.circle_id)) and (
        item.status == "submitted" or db.scalar(pending_flags().where(FeedbackFlag.post_id == item.id)))
    if not reviewing:
        profile_for(db, user)
        if item.circle_id and not is_member(db, user, item.circle_id):
            raise missing
        if item.user_id != user and not can_read(db, user, item):
            raise missing
    name = quote(file.path.rsplit("/", 1)[-1], safe="")
    return Response(file.content, media_type="application/octet-stream", headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{name}",
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


class Decision(BaseModel):
    decision: Literal["approve", "reject", "withdraw", "dismiss"]
    reason: str = Field(default="", max_length=300)


def require_reviewer(db, user):
    if not db.get(CommunityReviewer, user):
        raise HTTPException(403, "仅审核员可操作。")


def review_query():
    published = select(Discussion.id).where(Discussion.status == "published")
    return select(Discussion).where(
        (Discussion.status == "submitted") |
        ((Discussion.status == "published") & Discussion.id.in_(pending_flags()) &
         (Discussion.parent_id.is_(None) | Discussion.parent_id.in_(published))))


@router.get("/reviews")
def queue(db: DB, user: CurrentUser, circleId: str | None = None):
    query = review_query()
    if not manages(db, user, circleId):
        require_reviewer(db, user)
    if circleId:
        query = query.where(Discussion.circle_id == circleId)
    rows = db.scalars(query.order_by(Discussion.created_at)).all()
    return render_posts(db, rows, user, reviewing=True)


@router.post("/reviews/{post_id}")
def review(post_id: str, body: Decision, db: DB, user: CurrentUser):
    item = db.get(Discussion, post_id, with_for_update=True)
    if not item or not manages(db, user, item.circle_id):
        require_reviewer(db, user)
    if not item or not db.scalar(review_query().where(Discussion.id == post_id)):
        raise HTTPException(409, "这条记录已处理，请刷新。")
    if item.user_id == user:
        raise HTTPException(403, "不能审核自己的内容，请其他审核员处理。")
    decision, reason = body.decision, body.reason.strip()
    if (decision in ("approve", "reject")) != (item.status == "submitted"):
        raise HTTPException(409, "操作与当前状态不符。")
    if decision in ("reject", "withdraw") and not reason:
        raise HTTPException(422, "请填写原因。")
    if decision != "dismiss":
        moderate(db, post_id, decision)
        if decision != "approve":
            item.review_reason = reason
    db.execute(update(FeedbackFlag).where(FeedbackFlag.post_id == post_id).values(resolved=True))
    if item.circle_id and not db.get(CommunityReviewer, user):
        from ..models import CircleDecision
        audit = CircleDecision
    else:
        audit = CommunityReview
    db.add(audit(id=uuid4().hex, post_id=post_id, reviewer_id=user,
                 decision=decision, reason=reason, created_at=datetime.now(timezone.utc)))
    db.commit()
    return {"saved": True}

"""Learning groups are independent of enrollment. Only directory metadata is discoverable."""
from datetime import datetime, timedelta, timezone
import unicodedata
from uuid import NAMESPACE_URL, uuid4, uuid5

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ..auth.access import CurrentUser, DB
from ..models import Circle, CircleMember, CommunityProfile, Course, Discussion, FeedbackFlag
from ..materials.extract import extract
from ..materials.api import summary
from ..models import CommunityFile, Material, MaterialVersion
from .api import can_read, is_member, profile_for, render_posts, selected_courses, withdraw
from .resources import Tags

router = APIRouter(prefix="/api/community/circles", tags=["circles"])
hasher = PasswordHasher(time_cost=2, memory_cost=16384, parallelism=1)


def norm(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=2, max_length=48)
    intro: str = Field(min_length=1, max_length=300)
    tags: Tags
    notice: str = Field(default="", max_length=300)
    question: str = Field(default="", max_length=120)
    answers: list[str] = Field(default_factory=list, max_length=4)

    @model_validator(mode="after")
    def valid(self):
        if not self.tags or len(norm(self.name)) > 192 or any(
                "\x00" in s for s in [self.name, self.intro, self.notice, self.question]):
            raise ValueError("Invalid group details")
        if any(not 1 <= len(s) <= 80 for s in self.answers) or (not self.question and self.answers):
            raise ValueError("Invalid answers")
        return self


def require(db, user, cid, owner=False):
    profile_for(db, user)
    group = db.get(Circle, cid)
    if not group or not is_member(db, user, cid):
        raise HTTPException(403, "请先加入该学习圈。")
    if owner and group.owner_id != user:
        raise HTTPException(403, "仅圈主可管理。")
    return group


def configure(db, group, data):
    if data.question and not data.answers and data.question != group.question:
        raise HTTPException(422, "设置或修改问题时请填写正确答案。")
    if not data.question or data.answers:
        group.answers = [hasher.hash(norm(s)) for s in data.answers]
    group.question = data.question
    group.name, group.slug = data.name, norm(data.name)
    group.tags, group.intro, group.notice = data.tags, data.intro, data.notice
    db.add(group)
    try:
        db.flush()
    except IntegrityError as exc:
        raise HTTPException(409, "圈名已被使用。") from exc


@router.post("", status_code=201)
def create(data: Settings, db: DB, user: CurrentUser):
    profile_for(db, user, write=True)
    cid = uuid4().hex
    group = Circle(id=cid, owner_id=user, created_at=datetime.now(timezone.utc))
    configure(db, group, data)
    db.add(CircleMember(circle_id=cid, user_id=user, alias_id=uuid4().hex, status="active"))
    db.commit()
    return {"id": cid}


@router.put("/{cid}")
def edit(cid: str, data: Settings, db: DB, user: CurrentUser):
    profile_for(db, user, write=True)
    configure(db, require(db, user, cid, owner=True), data)
    db.commit()
    return {"id": cid}


class Join(BaseModel):
    answer: str = Field(default="", max_length=80)


def matches(digest, answer):
    try:
        return hasher.verify(digest, norm(answer))
    except VerifyMismatchError:
        return False


@router.post("/{cid}/join")
def join(cid: str, body: Join, db: DB, user: CurrentUser):
    profile_for(db, user, write=True)
    group = db.get(Circle, cid, with_for_update=True)
    if not group:
        raise HTTPException(404, "圈子不存在。")
    if not db.get(CommunityProfile, group.owner_id).enabled:
        raise HTTPException(409, "圈子暂不接收新成员。")
    m = db.get(CircleMember, (cid, user))
    if not m:
        m = CircleMember(circle_id=cid, user_id=user, alias_id=uuid4().hex, attempts=0)
        db.add(m)
    if m.status == "active":
        return {"joined": True}
    if m.status == "blocked":
        raise HTTPException(403, "你已被圈主移出。")
    now = datetime.now(timezone.utc)
    if m.retry_at and m.retry_at.replace(tzinfo=timezone.utc) > now:
        raise HTTPException(429, "尝试次数过多，十分钟后重试。")
    if group.question and not any(matches(d, body.answer) for d in group.answers):
        m.status = "pending"
        m.attempts += 1
        if m.attempts >= 5:
            m.retry_at, m.attempts = now + timedelta(minutes=10), 0
        db.commit()
        raise HTTPException(403, "答案不正确，请核对后再试。")
    m.status, m.attempts, m.retry_at = "active", 0, None
    db.commit()
    return {"joined": True}


@router.get("/{cid}/members")
def members(cid: str, db: DB, user: CurrentUser):
    require(db, user, cid, owner=True)
    rows = db.execute(select(CircleMember, CommunityProfile.nickname).join(
        CommunityProfile, CommunityProfile.user_id == CircleMember.user_id).where(
        CircleMember.circle_id == cid, CircleMember.status.in_(("active", "blocked")),
        CircleMember.user_id != user))
    return [{"id": m.alias_id, "nickname": nickname, "blocked": m.status == "blocked"} for m, nickname in rows]


@router.delete("/{cid}/members/{alias}")
def remove_member(cid: str, alias: str, db: DB, user: CurrentUser):
    profile_for(db, user, write=True)
    group = require(db, user, cid, owner=alias != "me")
    db.get(Circle, cid, with_for_update=True)
    m = db.scalar(select(CircleMember).where(CircleMember.circle_id == cid,
        CircleMember.user_id == user if alias == "me" else CircleMember.alias_id == alias).with_for_update())
    if not m or m.user_id == group.owner_id or m.status != "active":
        raise HTTPException(409, "不能移除圈主或非成员。")
    m.status = "left" if alias == "me" else "blocked"
    for row in db.scalars(select(Discussion).where(Discussion.circle_id == cid,
            Discussion.user_id == m.user_id, Discussion.status == "submitted").with_for_update()):
        withdraw(db, row)
    db.commit()
    return {"removed": True}


@router.post("/{cid}/members/{alias}/unblock")
def unblock(cid: str, alias: str, db: DB, user: CurrentUser):
    require(db, user, cid, owner=True)
    m = db.scalar(select(CircleMember).where(CircleMember.alias_id == alias,
        CircleMember.circle_id == cid, CircleMember.status == "blocked").with_for_update())
    if not m:
        raise HTTPException(404, "未找到被移出的成员。")
    m.status = "left"
    db.commit()
    return {"unblocked": True}


def relevance(query, name, tags, body):
    if not query:
        return 0
    name, tags, body = norm(name), [norm(t) for t in tags], norm(body)
    # Give exact labels precedence over repeated text.
    return (100 * (query == name) + 60 * (query in tags) + 25 * (query in name)
            + 12 * any(query in t for t in tags) + min(8, body.count(query)))


@router.get("")
def directory(db: DB, user: CurrentUser, q: str = Query("", max_length=80)):
    profile_for(db, user)
    query = norm(q).lstrip("#")
    titles = db.scalars(select(Course.title).where(Course.archived.is_(False),
        (Course.owner_id == user) | Course.id.in_(selected_courses(user)))).all()
    counts = dict(db.execute(select(CircleMember.circle_id, func.count()).where(
        CircleMember.status == "active").group_by(CircleMember.circle_id)).all())
    joined = dict(db.execute(select(CircleMember.circle_id, CircleMember.status).where(
        CircleMember.user_id == user)).all())
    posts = dict(db.execute(select(Discussion.circle_id, func.count()).where(
        Discussion.circle_id.is_not(None), Discussion.status == "published",
        Discussion.parent_id.is_(None)).group_by(Discussion.circle_id)).all())
    result = []
    for group in db.scalars(select(Circle).join(CommunityProfile, Circle.owner_id == CommunityProfile.user_id)
                            .where(CommunityProfile.enabled.is_(True)).order_by(Circle.created_at.desc())):
        score = relevance(query, group.name, group.tags, group.intro)
        if query and not score:
            continue
        terms = [norm(x) for x in [group.name, *group.tags]]
        matched = [title for title in titles if len(norm(title)) >= 2 and
                   (norm(title) in norm(group.intro) or any(len(t)>=2 and
                    (norm(title) in t or t in norm(title)) for t in terms))]
        member = joined.get(group.id) == "active"
        result.append({"id": group.id, "name": group.name, "tags": group.tags, "intro": group.intro,
                       "notice": group.notice if member else "", "question": group.question,
                       "joined": member, "blocked": joined.get(group.id) == "blocked",
                       "owner": group.owner_id == user, "members": counts.get(group.id, 0),
                       "posts": posts.get(group.id, 0), "matched": matched, "score": score})
    return sorted(result, key=lambda x: (-x["score"], -len(x["matched"]), -x["posts"], -x["members"]))


@router.get("/{cid}/posts")
def feed(cid: str, db: DB, user: CurrentUser, q: str = Query("", max_length=80), category: str = ""):
    require(db, user, cid)
    query = norm(q).lstrip("#")
    flags = set(db.scalars(select(FeedbackFlag.post_id).where(FeedbackFlag.user_id == user)))
    rows = db.scalars(select(Discussion).where(Discussion.circle_id == cid,
        (Discussion.user_id == user) | (Discussion.status == "published")
    ).order_by(Discussion.created_at.desc())).all()
    roots = []
    for row in rows:
        if row.id in flags or row.parent_id or (category and row.details.get("category") != category):
            continue
        question = (row.details.get("card") or {}).get("stem", "")
        score = relevance(query, row.title, row.details["tags"], row.text+" "+question)
        if not query or score:
            roots.append((score, row))
    visible = {r.id for _, r in roots if r.status == "published"}
    replies = [r for r in rows if r.parent_id in visible and r.id not in flags and r.status == "published"]
    return render_posts(db, [r for _, r in sorted(roots, key=lambda pair: -pair[0])] + replies, user)


class ImportTarget(BaseModel):
    courseId: str = Field(min_length=1, max_length=64)


@router.post("/{cid}/files/{file_id}/import")
def import_file(cid: str, file_id: str, body: ImportTarget, db: DB, user: CurrentUser):
    profile_for(db, user, write=True)
    require(db, user, cid)
    target = db.get(Course, body.courseId, with_for_update=True)
    if not target or target.archived or target.owner_id != user:
        raise HTTPException(403, "请选择自己的个人课程。")
    file = db.get(CommunityFile, file_id)
    post = db.get(Discussion, file.post_id, with_for_update=True) if file else None
    if not post or post.circle_id != cid or not can_read(db, user, post):
        raise HTTPException(404, "附件已不可用。")
    if not post.details.get("allowImport"):
        raise HTTPException(403, "分享者未许可导入。")
    key = uuid5(NAMESPACE_URL, f"circle/{user}/{target.id}/{file_id}").hex
    existing = db.scalar(select(MaterialVersion).where(
        MaterialVersion.material_id == key, MaterialVersion.revision == 1))
    if existing:
        return summary(existing)
    name = file.path.split("/")[-1]
    if len(name)>200:
        raise HTTPException(422, "文件名过长，不能导入。")
    result, pages = extract(name, file.content)
    result.update(circleImport=True, allowAI=post.details.get("allowAI", False))
    db.add(Material(id=key, owner_id=user, course_id=target.id, filename=name,
                    content="\n".join(pages.values())))
    db.flush()
    version = MaterialVersion(id=uuid4().hex, material_id=key, revision=1, filename=name,
                              original=file.content, outcome=result, pages=pages,
                              created_at=datetime.now(timezone.utc))
    db.add(version)
    db.commit()
    return summary(version)

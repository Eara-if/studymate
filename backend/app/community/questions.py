"""Opt-in public reference cards. Public responses never include the original post or attachment."""
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from sqlalchemy import func, select

from ..access import CurrentUser, DB
from ..ai.models import StudyMark
from ..ai.service import job_view, read_job
from ..models import (CommunityProfile, CommunityReviewer, Course, Discussion, Enrollment,
                      FeedbackFlag, QuestionCheck)

router = APIRouter(prefix="/api/community/questions", tags=["circle questions"])


def prepare_card(db, user, form, courses):
    course = form.publicCourseId
    if course and not db.scalar(courses.where(Course.id == course)):
        raise HTTPException(403, "仅可向已加入的预置课程投稿。")
    origin = "成员整理"
    if form.jobId:
        job = read_job(db, user, form.jobId)
        mark = db.get(StudyMark, (job.id, form.itemId))
        if (not mark or not mark.saved_at or mark.feedback == "incorrect"
                or job_view(db, job).status != "succeeded"):
            raise HTTPException(404, "该个人题卡已不可用。")
        item = next((i for i in job.result["items"] if i["id"] == form.itemId), None)
        if not item or item.get("type", "short") != "short":
            raise HTTPException(422, "目前支持简答题或问答题卡。")
        answer = item.get("text") or "\n".join(item["answerOrPoints"])
        if (form.stem != (item.get("stem") or job.request.get("question")) or form.answer != answer):
            raise HTTPException(409, "预览与题卡不一致，请重新选择。")
        origin = "演示样例" if job.provider["name"] == "localDemo" else "AI 生成"
        if course and origin == "演示样例":
            raise HTTPException(422, "演示样例不能提交公共核验。")
    return {"stem": form.stem.strip(), "answer": form.answer.strip(),
            "origin": origin, "publicCourseId": course or None}


def public_card(row):
    if not row or row.status != "published" or not row.circle_id or row.parent_id:
        return None
    card = (row.details or {}).get("card")
    return card if card and card.get("publicCourseId") else None


def public_visible(db, user, row):
    card = public_card(row)
    if not card or not db.get(Enrollment, (user, card["publicCourseId"])):
        return False
    if db.get(FeedbackFlag, (row.id, user)):
        return False
    return db.scalar(select(func.count()).select_from(QuestionCheck).where(
        QuestionCheck.post_id == row.id)) >= 2


def no_dispute(row):
    return ~select(FeedbackFlag.post_id).where(
        FeedbackFlag.post_id == row.id, FeedbackFlag.resolved.is_(False)).exists()


@router.get("")
def questions(db: DB, user: CurrentUser, check: bool = False):
    if check:
        if not db.get(CommunityReviewer, user):
            raise HTTPException(403, "需要平台审核权限。")
    else:
        profile = db.get(CommunityProfile, user)
        if not profile or not profile.enabled:
            raise HTTPException(403, "请先开启社群。")
    joined = set(db.scalars(select(Enrollment.course_id).where(Enrollment.user_id == user)))
    catalog = dict(db.execute(select(Course.id, Course.title).where(
        Course.owner_id.is_(None), Course.archived.is_(False))).all())
    votes = {}
    for post, reviewer in db.execute(select(QuestionCheck.post_id, QuestionCheck.reviewer_id)):
        votes.setdefault(post, set()).add(reviewer)
    hidden = set(db.scalars(select(FeedbackFlag.post_id).where(FeedbackFlag.user_id == user)))
    results = []
    for row in db.scalars(select(Discussion).where(
            Discussion.status == "published", Discussion.circle_id.is_not(None),
            Discussion.parent_id.is_(None), no_dispute(Discussion)).order_by(Discussion.created_at.desc())):
        card = public_card(row)
        if not card or card["publicCourseId"] not in catalog:
            continue
        reviewers = votes.get(row.id, set())
        if check:
            if row.user_id == user or len(reviewers) >= 2:
                continue
        elif len(reviewers) < 2 or card["publicCourseId"] not in joined or row.id in hidden:
            continue
        results.append({"id": row.id, "course": catalog[card["publicCourseId"]],
                        "card": card, "own": row.user_id == user,
                        "checks": len(reviewers), "checked": user in reviewers})
    return results


@router.put("/{post_id}/check")
def verify(post_id: str, db: DB, user: CurrentUser):
    if not db.get(CommunityReviewer, user):
        raise HTTPException(403, "只有平台审核员可以核对。")
    row = db.get(Discussion, post_id, with_for_update=True)
    if not public_card(row) or row.user_id == user:
        raise HTTPException(403, "不能核对该题目。")
    if not db.scalar(select(Discussion.id).where(Discussion.id == row.id, no_dispute(Discussion))):
        raise HTTPException(409, "存在未解决的举报，已暂停核对。")
    if not db.get(QuestionCheck, (post_id, user)):
        db.add(QuestionCheck(post_id=post_id, reviewer_id=user, checked_at=datetime.now(timezone.utc)))
    db.commit()
    return {"checked": True}

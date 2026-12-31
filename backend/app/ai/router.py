from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select

from ..auth.access import CurrentUser, DB, accessible_course
from ..models import Event, MaterialVersion, ReviewTask, User
from ..review.api import schedule_mistake
from .models import AiJob, Schema, StudyMark
from .models import AiConsent, CandidateResult, ConsentInput, ConsentResult, DISCLOSURE_VERSION, JobInput, JobResult
from .sources import catalog_source
from .provider import Provider, get_provider
from .service import change_consent, job_view, queue_job, read_job, trial_access, trial_allowed, write

router = APIRouter(prefix="/api/ai", tags=["ai"])
ConfiguredProvider = Annotated[Provider | None, Depends(get_provider)]


@router.get("/catalog/{course_id}")
def catalog_material(course_id: str, db: DB, user: CurrentUser):
    shared = catalog_source(db, user, accessible_course(db, user, course_id))
    if not shared:
        return []
    version, _, name = shared
    return [{"materialId": "catalog", "materialVersionId": version, "name": name,
             "revision": 1, "processingStatus": "completed"}]


@router.get("/catalog/{course_id}/{version}/pages/{page}")
def catalog_page(course_id: str, version: str, page: int, db: DB, user: CurrentUser):
    shared = catalog_source(db, user, accessible_course(db, user, course_id))
    if not shared or version != shared[0] or str(page) not in shared[1]:
        raise HTTPException(404, "课程来源已不可用。")
    return {"text": shared[1][str(page)]}


@router.get("/consents/disclosure")
def disclosure(provider: ConfiguredProvider):
    name = provider.name if provider else "unavailable"
    scope = {
        "DeepSeek": "发送你的问题、任务要求和所选资料的必要文字片段给 DeepSeek。请勿填写敏感信息。",
        "localDemo": "演示模式仅摘录资料或生成固定示例，不调用外部模型。",
    }.get(name, "模型服务未启用。你仍可查看课程资料。")
    return {"disclosureVersion": DISCLOSURE_VERSION, "provider": name, "scope": scope}


@router.get("/access")
def access(db: DB, user: CurrentUser, provider: ConfiguredProvider, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    return {"mode": trial_access(db, user, provider)}


@router.get("/consents", response_model=ConsentResult)
def consent_status(db: DB, user: CurrentUser, provider: ConfiguredProvider, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    row = db.scalar(select(AiConsent).where(AiConsent.user_id == user))
    if row is None:
        raise HTTPException(404, "AI consent not found")
    name = provider.name if provider else "unavailable"
    return ConsentResult(consent_id=row.id, version=row.version,
                         active=row.revoked_at is None and row.disclosure_version == DISCLOSURE_VERSION
                         and row.provider_name == name)


@router.post("/consents", response_model=ConsentResult)
def grant_consent(body: ConsentInput, db: DB, user: CurrentUser, provider: ConfiguredProvider):
    if not provider:
        raise HTTPException(503, "模型服务未启用。")
    if not trial_allowed(db, user, provider):
        raise HTTPException(403, "AI 功能正在限定账号试用。")
    return change_consent(db, user, body.accepted, datetime.now(timezone.utc),
                          provider_name=provider.name if provider else "unavailable")


@router.delete("/consents", response_model=ConsentResult)
def revoke_consent(db: DB, user: CurrentUser):
    return change_consent(db, user, False, datetime.now(timezone.utc))


@router.post("/jobs", response_model=JobResult, status_code=202)
def create_job(body: JobInput, db: DB, user: CurrentUser, provider: ConfiguredProvider,
               request: Request, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    job_id = queue_job(db, user, body, provider, datetime.now(timezone.utc))
    notify = getattr(request.app.state, "notify_ai", None)
    if notify:
        notify()
    response.headers["Location"] = f"/api/ai/jobs/{job_id}"
    return job_view(db, read_job(db, user, job_id))


@router.get("/jobs/{job_id}", response_model=JobResult)
def get_job(job_id: str, db: DB, user: CurrentUser, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    return job_view(db, read_job(db, user, job_id))


@router.get("/jobs/{job_id}/candidates", response_model=CandidateResult)
def get_candidates(job_id: str, db: DB, user: CurrentUser, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    job = read_job(db, user, job_id)
    if job_view(db, job).status != "succeeded":
        raise HTTPException(404, "AI candidates not available")
    return {"jobId": job.id, "purpose": job.purpose, "verificationStatus": "aiUnverified",
            "items": job.result["items"]}


def review_topic(db, job, item):
    points = item.get("knowledgePointIds") or job.request.get("knowledgePointIds") or []
    if len(points) == 1:
        return points[0].strip()
    if item.get("reviewTopic"):
        return item["reviewTopic"]
    if points:
        return points[0].strip()
    if topic := job.request.get("question"):
        return topic.strip()[:128]
    # Earlier jobs did not record a concept. Group by the cited source instead of the question.
    ref = item["sourceRefs"][0]
    version = ref["materialVersionId"]
    if version.startswith("catalog-"):
        from ..models import Course
        source = catalog_source(db, job.user_id, db.get(Course, job.course_id))
        if source:
            text = source[1].get(ref["location"].split(":")[1], "")
            if text:
                return text.split("：", 1)[0].splitlines()[0][:128]
    material = db.get(MaterialVersion, version)
    return material.filename[:128] if material else "课程资料"


class StudyAnswer(Schema):
    answer: str | bool | list[str]


@router.post("/jobs/{job_id}/items/{item_id}/check")
def check_answer(job_id: str, item_id: str, body: StudyAnswer, db: DB, user: CurrentUser):
    db.get(User, user, with_for_update=True)
    job = read_job(db, user, job_id)
    if job_view(db, job).status != "succeeded" or job.purpose != "questionGeneration":
        raise HTTPException(404, "题目已不可用。")
    item = next((row for row in job.result["items"] if row["id"] == item_id), None)
    if item is None:
        raise HTTPException(404, "题目已不可用。")
    expected, answer, kind = item["answerOrPoints"], body.answer, item["type"]
    if kind == "multiple":
        valid = isinstance(answer, list) and bool(answer) and len(answer) == len(set(answer)) and set(answer) <= set(item["options"])
        correct = valid and set(answer) == set(expected)
    elif kind == "fill":
        slots = expected if isinstance(expected, list) else [expected]
        values = answer if isinstance(answer, list) else [answer]
        valid = len(slots) == len(values) and all(isinstance(v, str) and v.strip() for v in values)
        correct = valid and all(v.strip() == e.strip() for v, e in zip(values, slots))
    elif kind == "short":
        valid = isinstance(answer, str) and bool(answer.strip())
        correct = None
    else:
        valid = isinstance(answer, bool) if kind == "trueFalse" else answer in item["options"]
        correct = answer == expected
    if not valid:
        raise HTTPException(422, "请填写完整答案。")
    mark = db.get(StudyMark, (job_id, item_id))
    if mark and mark.feedback == "incorrect":
        raise HTTPException(409, "题目已标记有误。")
    if kind == "short":
        submission = Event(user_id=user, course_id=job.course_id, kind="aiShortSubmitted",
                           occurred_at=datetime.now(timezone.utc),
                           payload={"itemId": item_id, "topic": review_topic(db, job, item)})
        db.add(submission)
        db.flush()
        result = {"correct": None, "assessmentId": submission.id}
        db.commit()
        return result
    topic = review_topic(db, job, item)
    now = datetime.now(timezone.utc)
    db.add(Event(user_id=user, course_id=job.course_id, kind="aiObjectiveSubmitted", occurred_at=now,
                 payload={"itemId": item_id, "topic": topic, "score": int(correct)}))
    if correct:
        db.commit()
        return {"correct": True}
    task = schedule_mistake(db, user, job.course_id, topic, now)
    db.add(Event(user_id=user, course_id=job.course_id, kind="aiMistake", occurred_at=now,
                 payload={"taskId": task.id, "jobId": job.id, "itemId": item_id, "topic": topic}))
    result = {"correct": False, "reviewTaskId": task.id, "topic": topic, "due": task.due.isoformat()}
    db.commit()
    return result


class ShortAssessment(Schema):
    value: Literal["掌握", "部分掌握", "需要复习"]


@router.put("/assessments/{submission_id}")
def assess_short(submission_id: int, body: ShortAssessment, db: DB, user: CurrentUser):
    db.get(User, user, with_for_update=True)
    submission = db.get(Event, submission_id)
    if not submission or submission.user_id != user or submission.kind != "aiShortSubmitted":
        raise HTTPException(404, "简答记录不可用。")
    accessible_course(db, user, submission.course_id)
    db.add(Event(user_id=user, course_id=submission.course_id, kind="aiShortAssessed",
                 occurred_at=datetime.now(timezone.utc),
                 payload={"submissionId": submission_id, "value": body.value}))
    db.commit()
    return {"value": body.value}


@router.get("/reviews/{task_id}/questions")
def review_questions(task_id: str, db: DB, user: CurrentUser, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    task = db.get(ReviewTask, task_id)
    if not task or task.user_id != user or task.status != "open":
        raise HTTPException(404, "复习任务不可用。")
    accessible_course(db, user, task.course_id)
    events = db.scalars(select(Event).where(
        Event.user_id == user, Event.course_id == task.course_id, Event.kind == "aiMistake"
    ).order_by(Event.id.desc()))
    cards = []
    seen = set()
    for event in events:
        link = event.payload
        if link["topic"] != task.knowledge_point or link["itemId"] in seen:
            continue
        seen.add(link["itemId"])
        job = db.get(AiJob, link["jobId"])
        if not job or job.user_id != user or job.course_id != task.course_id or job_view(db, job).status != "succeeded":
            continue
        mark = db.get(StudyMark, (job.id, link["itemId"]))
        if mark and mark.feedback == "incorrect":
            continue
        item = next((row for row in job.result["items"] if row["id"] == link["itemId"]), None)
        if item:
            cards.append(card(job, item, mark))
    return cards


class MarkChange(Schema):
    feedback: Literal["helpful", "unhelpful", "incorrect"] | None = None
    saved: bool | None = None


def card(job, item, mark):
    return {**item, "jobId": job.id, "question": job.request.get("question"),
            "feedback": mark.feedback if mark else None,
            "saved": bool(mark and mark.saved_at), "verificationStatus": "aiUnverified",
            "demo": job.provider["name"] == "localDemo"}


@router.put("/jobs/{job_id}/items/{item_id}")
def mark_item(job_id: str, item_id: str, body: MarkChange, db: DB, user: CurrentUser):
    with write(db):
        db.get(User, user, with_for_update=True)
        job = read_job(db, user, job_id)
        if job_view(db, job).status != "succeeded":
            raise HTTPException(404, "来源已不可用。")
        item = next((row for row in job.result["items"] if row["id"] == item_id), None)
        if not item:
            raise HTTPException(404, "未找到这条回答。")
        mark = db.get(StudyMark, (job_id, item_id))
        if not mark:
            mark = StudyMark(job_id=job_id, item_id=item_id)
            db.add(mark)
        if body.feedback:
            if body.feedback == "incorrect" or mark.feedback == "incorrect":
                db.add(Event(user_id=user, course_id=job.course_id, kind="aiQuestionFlag",
                             occurred_at=datetime.now(timezone.utc),
                             payload={"itemId": item_id, "excluded": body.feedback == "incorrect"}))
            mark.feedback = body.feedback
            if body.feedback == "incorrect":
                mark.saved_at = None
        if body.saved:
            if mark.feedback == "incorrect":
                raise HTTPException(409, "已标记有误，不能加入练习。")
            if not (item.get("stem") or (job.purpose == "explanation" and job.request.get("question"))):
                raise HTTPException(422, "只能保存完整的问题和解答。")
            mark.saved_at = mark.saved_at or datetime.now(timezone.utc)
        elif body.saved is False:
            mark.saved_at = None
        return card(job, item, mark)


def completed_items(db, user, course_id):
    events = db.scalars(select(Event).where(
        Event.user_id == user, Event.course_id == course_id,
        Event.kind.in_(("aiShortSubmitted", "aiObjectiveSubmitted"))
    ).order_by(Event.id.desc()))
    return list(dict.fromkeys(event.payload["itemId"] for event in events))


@router.get("/study")
def study(courseId: str, db: DB, user: CurrentUser, response: Response):
    """Resume the last task and show only cards backed by currently accessible sources."""
    response.headers["Cache-Control"] = "private, no-store"
    accessible_course(db, user, courseId)
    query = select(AiJob).where(AiJob.user_id == user, AiJob.course_id == courseId,
                                AiJob.purpose.in_(("explanation", "questionGeneration")))
    latest = db.scalar(query.order_by(AiJob.created_at.desc(), AiJob.id.desc()).limit(1))
    marks = db.scalars(select(StudyMark).join(AiJob).where(
        AiJob.user_id == user, AiJob.course_id == courseId, StudyMark.saved_at.is_not(None)
    ).order_by(StudyMark.saved_at.desc())).all()
    cards, available = [], {}
    for mark in marks:
        if mark.job_id not in available:
            job = db.get(AiJob, mark.job_id)
            available[mark.job_id] = job if job_view(db, job).status == "succeeded" else None
        job = available[mark.job_id]
        if job:
            item = next((row for row in job.result["items"] if row["id"] == mark.item_id), None)
            if item:
                cards.append(card(job, item, mark))
    done = completed_items(db, user, courseId)
    archived = []
    if done:
        for job in db.scalars(query.where(AiJob.purpose == "questionGeneration", AiJob.status == "succeeded")):
            items = [item for item in job.result["items"] if item["id"] in done]
            if not items or job_view(db, job).status != "succeeded":
                continue
            for item in items:
                mark = db.get(StudyMark, (job.id, item["id"]))
                if not mark or mark.feedback != "incorrect":
                    archived.append(card(job, item, mark))
    return {"latestJobId": latest.id if latest else None, "cards": cards, "completed": archived}


@router.get("/jobs/{job_id}/study")
def study_result(job_id: str, db: DB, user: CurrentUser, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    job = read_job(db, user, job_id)
    if job_view(db, job).status != "succeeded":
        raise HTTPException(404, "当前结果不可用。")
    return [card(job, item, db.get(StudyMark, (job.id, item["id"]))) for item in job.result["items"]]

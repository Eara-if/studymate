"""Resolve planned topics against the learner's currently accessible course resources."""
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Response
from sqlalchemy import select

from ..auth.access import CurrentUser, DB, accessible_course
from ..ai.router import study
from ..ai.sources import catalog_source
from ..models import Material, MaterialVersion, Practice, PracticeItem, QuestionVersion, ReviewTask
from ..practice.preview import preview

router = APIRouter(tags=["planning"])


@router.get("/api/courses/{course_id}/plan-topics")
def plan_topics(course_id: str, db: DB, user: CurrentUser):
    accessible_course(db, user, course_id)
    prompts = db.scalars(select(QuestionVersion.prompt).select_from(QuestionVersion).join(PracticeItem).join(Practice)
                        .where(Practice.user_id == user, Practice.course_id == course_id,
                               QuestionVersion.course_id == course_id))
    topics = {p["topic"] for p in prompts if p and p.get("topic")}
    topics.update(db.scalars(select(ReviewTask.knowledge_point).where(
        ReviewTask.user_id == user, ReviewTask.course_id == course_id)))
    return sorted(topics)


@router.get("/api/courses/{course_id}/plan-resources")
def resources(course_id: str, topic: str, activity: Literal["exercise", "learn", "review"],
              db: DB, user: CurrentUser, response: Response):
    course = accessible_course(db, user, course_id)
    response.headers["Cache-Control"] = "private, no-store"
    key = "".join(topic.casefold().split())
    result = {"questions": [], "cards": [], "readings": [], "practiceId": None}

    def matches(text):
        return key in "".join((text or "").casefold().split())

    if not key:
        return result
    if activity == "exercise":
        bank = preview(course_id, db, user)
        result["practiceId"] = bank["practiceId"]
        result["questions"] = [q for q in bank["questions"] if not q.get("paused")
                               and (matches(q["topic"]) or matches(q["stem"]) or (topic == "错题处理" and q["due"]))][:5]
        if len(result["questions"]) < 5:
            cards = study(course_id, db, user, response)["cards"]
            result["cards"] = [c for c in cards if any(matches(text) for text in
                               [c.get("stem"), c.get("question"), *c.get("knowledgePointIds", [])])][:5-len(result["questions"])]
        return result

    def add_pages(name, pages, url):
        for page, text in sorted(pages.items(), key=lambda pair: int(pair[0])):
            if matches(text) or matches(name):
                index = text.casefold().find(topic.casefold())
                offset = max(0, index - 50)
                result["readings"].append({"title": name, "page": page, "text": text[offset:offset+400],
                                           "url": url + "#page=" + page if url else None})
                break

    rows = db.execute(select(MaterialVersion.material_id, MaterialVersion.id, MaterialVersion.filename,
                             MaterialVersion.pages, MaterialVersion.revision)
                      .join(Material).where(Material.owner_id == user, Material.course_id == course_id)
                      .order_by(MaterialVersion.created_at.desc(), MaterialVersion.revision.desc()))
    seen = set()
    for mid, vid, name, pages, _ in rows:
        if mid in seen:
            continue
        seen.add(mid)
        base = "/api/courses/" + quote(course_id, safe="") + "/materials/" + quote(mid, safe="")
        add_pages(name, pages, base + "/versions/" + quote(vid, safe="") + "/file")
        if len(result["readings"]) == 5:
            break
    shared = catalog_source(db, user, course)
    if shared:
        add_pages(shared[2], shared[1], None)
    return result

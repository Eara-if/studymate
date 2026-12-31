"""Install the public catalog and, for local demos only, synthetic users."""
from datetime import datetime, timedelta, timezone
from secrets import token_urlsafe
from uuid import uuid4

from sqlalchemy import exists, func, insert, select
from sqlalchemy.orm import Session

from .practice.banks import data_structures_2009_2017 as ds_early, data_structures_2018_2026 as ds_recent, physics
from .practice.banks.tutorials import LESSONS, questions
from .practice.banks.calculus import ITEMS, SOURCES
from .auth.access import token_digest
from .db import engine
from .models import Course, LoginSession, Material, Practice, PracticeItem, QuestionVersion, User


EXAM_BANKS = {
    "data-structures": ds_early.ITEMS + ds_recent.ITEMS,
    "physics": physics.ITEMS,
}


def sample_keys(db):
    # Existing practices keep their single-blank item and saved submissions.
    paired = db.get(QuestionVersion, "sample-v10") is None
    return ["sample-v10-pair" if i == 10 and paired else f"sample-v{i}" for i in range(1, len(ITEMS) + 1)]


def seed_catalog(db: Session):
    """Insert missing built-in courses and questions, preserving existing versions."""
    for key, name in (("physics", "大学物理"), ("data-structures", "数据结构"),
                      ("sample-course", "高等数学")):
        if db.get(Course, key) is None:
            db.add(Course(id=key, title=name))
    db.flush()
    keys = sample_keys(db)
    for i, (page, kind, stem, choices, answer) in enumerate(ITEMS, 1):
        key = keys[i - 1]
        if key == "sample-v10-pair":
            stem = "若 F′(x)=2，F(0)=1，请依次填写 F(1) 和 F(2) 的值。"
            answer = ["3", "5"]
        topic, text = SOURCES[page]
        question = db.get(QuestionVersion, key)
        if question is None:
            question = QuestionVersion(id=key, course_id="sample-course",
                                       knowledge_point="sample-topic" if i <= 2 else topic,
                                       kind=kind, verification="verified", answer=answer)
            db.add(question)
        if question.prompt is None:
            question.prompt = {"topic": topic, "stem": stem, "options": choices,
                           "source": {"page": page, "text": text, "title": "高等数学 · 课程讲义"}}
    exam_ids = [q.id for bank in EXAM_BANKS.values() for q in bank]
    existing = set(db.scalars(select(QuestionVersion.id).where(QuestionVersion.id.in_(exam_ids))))
    for course, bank in EXAM_BANKS.items():
        for q in bank:
            if q.id in existing:
                continue
            db.add(QuestionVersion(
                id=q.id, course_id=course, knowledge_point=q.topic, kind=q.kind,
                verification="verified", answer={"value": q.answer} if q.kind == "fill" else q.answer,
                prompt={"topic": q.topic, "stem": q.stem, "options": q.options,
                        "source": q.source, "explanation": q.explanation},
            ))
    for course in LESSONS:
        for key, topic, answer, prompt in questions(course):
            if db.get(QuestionVersion, key) is None:
                db.add(QuestionVersion(id=key, course_id=course, knowledge_point=topic,
                                       kind="single", verification="verified", answer=answer, prompt=prompt))
    db.flush()
    ensure_practice(db)
    return keys


def seed(db: Session):
    for user in ("demo-a", "demo-b"):
        db.merge(User(id=user))
    db.flush()
    seed_catalog(db)
    for user in ("demo-a", "demo-b"):
        if db.get(Course, user + "-course") is None:
            db.add(Course(id=user + "-course", title="个人学习示例", owner_id=user))
    db.flush()
    for user in ("demo-a", "demo-b"):
        db.merge(Material(id=user + "-file", course_id=user + "-course", owner_id=user,
                          filename="example.txt", content="Synthetic file for " + user))


def ensure_practice(db: Session, user_id: str | None = None):
    """Assign missing items on signup or backfill all learners during catalog bootstrap."""
    banks = {"sample-course": sample_keys(db)}
    banks.update({course: [q.id for q in bank] for course, bank in EXAM_BANKS.items()})
    for course, keys in banks.items():
        keys.extend(key for key, *_ in questions(course))
        public = db.get(Course, course)
        if not public or public.owner_id is not None or public.archived:
            continue
        missing = select(User.id).where(~exists().where(
            Practice.user_id == User.id, Practice.course_id == course))
        if user_id is not None:
            missing = missing.where(User.id == user_id)
        for uid in db.scalars(missing):
            # Retain legacy demo IDs used by stored submissions and local clients.
            key = uid + "-practice" if course == "sample-course" and len(uid) <= 55 else uuid4().hex
            db.add(Practice(id=key, course_id=course, user_id=uid))
        db.flush()

        # Use the same first practice per learner as /preview. Never attach other versions
        # (e.g. corrections or private drafts) merely because their course matches.
        active = select(func.min(Practice.id)).where(Practice.course_id == course)
        if user_id is not None:
            active = active.where(Practice.user_id == user_id)
        pairs = (select(Practice.id, QuestionVersion.id)
                 .join(QuestionVersion, QuestionVersion.course_id == Practice.course_id)
                 .where(Practice.id.in_(active.group_by(Practice.user_id)), QuestionVersion.id.in_(keys),
                        ~exists().where(PracticeItem.practice_id == Practice.id,
                                        PracticeItem.question_id == QuestionVersion.id)))
        db.execute(insert(PracticeItem).from_select(["practice_id", "question_id"], pairs))


def issue_session(db: Session, user_id: str) -> str:
    token = token_urlsafe(32)
    db.add(LoginSession(digest=token_digest(token), user_id=user_id,
                        expires_at=datetime.now(timezone.utc) + timedelta(hours=8)))
    return token


if __name__ == "__main__":
    with Session(engine) as db, db.begin():
        seed(db)


def session_cli():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("user", choices=["demo-a", "demo-b"])
    args = parser.parse_args()
    with Session(engine) as db, db.begin():
        token = issue_session(db, args.user)
    print(token)

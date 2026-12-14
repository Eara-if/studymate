"""Install synthetic data and create short-lived local session cookies."""
from datetime import datetime, timedelta, timezone
from secrets import token_urlsafe

from sqlalchemy.orm import Session

from .practice.bank import ITEMS, SOURCES
from .access import token_digest
from .db import engine
from .models import Course, LoginSession, Material, Practice, PracticeItem, QuestionVersion, User


def seed(db: Session):
    for user in ("demo-a", "demo-b"):
        db.merge(User(id=user))
    db.flush()
    for key, name in (("physics", "大学物理"), ("data-structures", "数据结构")):
        db.merge(Course(id=key, title=name))
    db.merge(Course(id="sample-course", title="Sample course"))
    for user in ("demo-a", "demo-b"):
        if db.get(Course, user + "-course") is None:
            db.add(Course(id=user + "-course", title="个人学习示例", owner_id=user))
    db.flush()
    for user in ("demo-a", "demo-b"):
        db.merge(Material(id=user + "-file", course_id=user + "-course", owner_id=user,
                          filename="example.txt", content="Synthetic file for " + user))
        db.merge(Practice(id=user + "-practice", course_id="sample-course", user_id=user))
    for i, (page, kind, stem, choices, answer) in enumerate(ITEMS, 1):
        key = f"sample-v{i}"
        topic, text = SOURCES[page]
        question = db.get(QuestionVersion, key)
        if question is None:
            question = QuestionVersion(id=key, course_id="sample-course",
                                       knowledge_point="sample-topic" if i <= 2 else topic,
                                       kind=kind, verification="verified", answer=answer)
            db.add(question)
        question.prompt = {"topic": topic, "stem": stem, "options": choices,
                           "source": {"page": page, "text": text, "title": "高等数学 · 课程讲义"}}
    db.flush()
    for user in ("demo-a", "demo-b"):
        for i in range(1, len(ITEMS) + 1):
            db.merge(PracticeItem(practice_id=user + "-practice", question_id=f"sample-v{i}"))


def ensure_practice(db: Session, user_id: str):
    """Reuse the seeded public question bank, never another student's attempts."""
    if not db.get(Course, "sample-course"):
        return
    practice_id = user_id + "-practice"
    db.add(Practice(id=practice_id, course_id="sample-course", user_id=user_id))
    db.flush()
    for i in range(1, len(ITEMS) + 1):
        if db.get(QuestionVersion, f"sample-v{i}"):
            db.add(PracticeItem(practice_id=practice_id, question_id=f"sample-v{i}"))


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

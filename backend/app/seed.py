"""Install synthetic data and create short-lived local session cookies."""
from datetime import datetime, timedelta, timezone
from secrets import token_urlsafe

from sqlalchemy.orm import Session

from .practice.bank import ITEMS, SOURCES
from .access import token_digest
from .db import engine
from .models import Course, LoginSession, Material, Practice, PracticeItem, QuestionVersion, User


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
    db.flush()
    return keys


def seed(db: Session):
    for user in ("demo-a", "demo-b"):
        db.merge(User(id=user))
    db.flush()
    keys = seed_catalog(db)
    for user in ("demo-a", "demo-b"):
        if db.get(Course, user + "-course") is None:
            db.add(Course(id=user + "-course", title="个人学习示例", owner_id=user))
    db.flush()
    for user in ("demo-a", "demo-b"):
        db.merge(Material(id=user + "-file", course_id=user + "-course", owner_id=user,
                          filename="example.txt", content="Synthetic file for " + user))
        db.merge(Practice(id=user + "-practice", course_id="sample-course", user_id=user))
    for user in ("demo-a", "demo-b"):
        for key in keys:
            db.merge(PracticeItem(practice_id=user + "-practice", question_id=key))


def ensure_practice(db: Session, user_id: str):
    """Reuse the seeded public question bank, never another student's attempts."""
    if not db.get(Course, "sample-course"):
        return
    practice_id = user_id + "-practice"
    db.add(Practice(id=practice_id, course_id="sample-course", user_id=user_id))
    db.flush()
    for key in sample_keys(db):
        if db.get(QuestionVersion, key):
            db.add(PracticeItem(practice_id=practice_id, question_id=key))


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

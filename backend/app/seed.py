"""Install synthetic data and create short-lived local session cookies."""
from datetime import datetime, timedelta, timezone
from secrets import token_urlsafe

from sqlalchemy.orm import Session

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
        db.merge(Course(id=user + "-course", title="Private " + user, owner_id=user))
    db.flush()
    for user in ("demo-a", "demo-b"):
        db.merge(Material(id=user + "-file", course_id=user + "-course", owner_id=user,
                          filename="example.txt", content="Synthetic file for " + user))
        db.merge(Practice(id=user + "-practice", course_id="sample-course", user_id=user))
    for question_id, answer in (("sample-v1", "A"), ("sample-v2", "B")):
        if db.get(QuestionVersion, question_id) is None:
            db.add(QuestionVersion(id=question_id, course_id="sample-course", knowledge_point="sample-topic",
                                   kind="single", verification="verified", answer=answer))
    db.flush()
    for user in ("demo-a", "demo-b"):
        for question_id in ("sample-v1", "sample-v2"):
            db.merge(PracticeItem(practice_id=user + "-practice", question_id=question_id))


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

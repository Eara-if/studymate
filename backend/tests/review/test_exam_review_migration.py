"""Upgrade pinned and pre-pin course plans without touching historical weeks."""
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import MetaData, Table, create_engine, select
from sqlalchemy.orm import Session

from app.models import Course, Event, PlanDraftRow, PlanExam, PlanVersionRow, ReviewTask, User
from app.review.schedule import SHANGHAI, course_exam


def test_backfill_existing_exams(tmp_path):
    url = "sqlite:///" + str(tmp_path / "exam.sqlite")

    def upgrade(target):
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", target],
                       cwd=Path(__file__).resolve().parents[2],
                       env={**os.environ, "DATABASE_URL": url}, check=True)

    upgrade("0017_plan_exams")
    engine = create_engine(url)
    old = Table("review_tasks", MetaData(), autoload_with=engine)
    now = datetime.now(timezone.utc)
    today = now.astimezone(SHANGHAI).date()
    exam = today + timedelta(days=10)
    original = today + timedelta(days=30)
    try:
        with Session(engine) as db, db.begin():
            db.add(Course(id="course", title="Example"))
            for user in ("pinned", "legacy", "other"):
                db.add(User(id=user))
                db.flush()
                db.execute(old.insert().values(id=user, user_id=user, course_id="course", knowledge_point="A",
                                               due=original, original_due=original, streak=4, status="open"))
            db.add(PlanExam(user_id="pinned", course_id="course", exam_date=exam))
            db.execute(old.insert().values(id="early", user_id="pinned", course_id="course", knowledge_point="B",
                                           due=today, original_due=original, streak=0, status="open"))
            db.add(PlanDraftRow(id="d", user_id="legacy", course_id="course",
                                payload={"request": {"goal": {"exam_date": exam.isoformat()}}}))
            db.flush()
            db.add(PlanVersionRow(user_id="legacy", course_id="course", draft_id="d",
                                  submission_id="s", confirmed_at=now))
        upgrade("head")
        with Session(engine) as db:
            for user in ("pinned", "legacy"):
                task = db.get(ReviewTask, user)
                assert course_exam(db, user, "course") == exam
                assert task.due == today + timedelta(days=5)
                assert task.original_due == original and task.exam_state == "check"
            other = db.get(ReviewTask, "other")
            assert other.due == original and other.exam_state is None
            events = db.scalars(select(Event).where(Event.kind == "reviewExamAdjusted"))
            assert sorted(e.payload["taskId"] for e in events) == ["legacy", "pinned"]
            early = db.get(ReviewTask, "early")
            assert early.due == today and early.exam_state is None
            limit, = db.scalars(select(Event).where(Event.kind == "reviewExamLimit"))
            assert limit.payload == {"taskId": "early", "examDate": exam.isoformat(),
                                     "limit": (today + timedelta(days=5)).isoformat()}
    finally:
        engine.dispose()

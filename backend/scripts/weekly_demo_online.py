import argparse
import os
from datetime import datetime, timedelta, timezone
from secrets import token_urlsafe
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session


def populate(db, password):
    from app.auth.accounts import hasher
    from app.models import Account, Enrollment, User, Practice
    from app.seed import ensure_practice
    from app.practice import api
    from app.practice.banks.tutorials import LESSONS, questions
    from app.reports.service import capture_week, plan_suggestion, SHANGHAI
    from app.reports.router import create_plan_draft
    from app.planning.models import DraftCreateRequest, ConfirmRequest
    from app.planning.store import PlanStore
    from unittest.mock import patch

    user = "weekly_demo"
    if db.get(User, user) or db.scalar(select(Account).where(Account.username == user)):
        raise SystemExit("weekly_demo already exists. No changes made.")
    now = datetime.now(SHANGHAI)
    monday = now.date() - timedelta(days=now.weekday())
    db.add(User(id=user))
    db.flush()
    db.add(Account(user_id=user, username=user, nickname="周报测试", password_hash=hasher.hash(password)))
    ensure_practice(db, user)
    for course in LESSONS:
        db.add(Enrollment(user_id=user, course_id=course))
        practice = db.scalar(select(Practice).where(Practice.course_id == course, Practice.user_id == user))
        for week in (2, 1, 0):
            for i, (key, topic, answer, prompt) in enumerate(questions(course)):
                day = monday - timedelta(days=week*7) + timedelta(days=i%6)
                at = datetime.combine(day, datetime.min.time(), SHANGHAI) + timedelta(hours=8+i//6)
                if at > now:
                    continue
                wrong = (i+week)%4 != 0 and i < 12
                choice = "ABC"[("ABC".index(answer)+1)%3] if wrong else answer
                with patch.object(api, "datetime") as clock:
                    clock.now.return_value = at.astimezone(timezone.utc)
                    api.submit(api.Submission(courseId=course, practiceId=practice.id,
                               questionVersionId=key, submissionId=uuid4().hex,
                               answer=None if i == 17 else choice, skipped=i == 17), db, user)
        report = capture_week(db, user, course, monday)
        suggestion = plan_suggestion(report, 300)
        if not suggestion.adjustments:
            raise RuntimeError(f"No suggestions for {course}")
        print(course, len(suggestion.adjustments), "suggestions")
        if course == "sample-course":
            request = DraftCreateRequest(week_start=suggestion.week_start, policy_version="adaptive-v1",
                goal=dict(exam_date=monday+timedelta(days=42), scope=["定积分"],
                          availability=[dict(weekday=i, start="18:00", end="19:00") for i in range(5)]),
                content_items=[dict(topic="定积分", kind="new")])
            store = PlanStore(db, user)
            draft = create_plan_draft(report.aggregate_id, request, db, user, store)
            if not any(t.kind == "review" for t in draft.tasks):
                raise RuntimeError("No review tasks")
            store.confirm(draft.draft_id, ConfirmRequest(expected_version=None, submission_id=uuid4().hex), 1)
            print("Confirmed", len(draft.tasks), "tasks")


def run(engine, apply):
    password = token_urlsafe(16)
    # Service methods commit their sessions. Keep the outer transaction under CLI control.
    with engine.connect() as conn:
        with conn.begin() as transaction:
            with Session(conn, join_transaction_mode="rollback_only") as db:
                populate(db, password)
                db.commit()
            if not transaction.is_active:
                raise RuntimeError("Import aborted")
            if not apply:
                transaction.rollback()
    if apply:
        print("Created weekly_demo. Password:", password)
    else:
        print("Dry run passed. Rolled back.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="Save the demo account")
    args = parser.parse_args()
    from app.launch import database_url
    os.environ["DATABASE_URL"] = database_url(os.getenv("DATABASE_URL"))
    from app.db import engine
    run(engine, args.apply)

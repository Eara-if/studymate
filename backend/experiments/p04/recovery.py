"""Reproduce P04 R01/02/04/05/06/07/08 locally. Run from backend, without -O."""
from __future__ import annotations

import argparse
import json
import os
import platform
import sqlite3
import subprocess
import tempfile
from contextlib import ExitStack, contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import create_engine, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

# Set before importing app.db (loads .env). No shared database, public service or AI.
os.environ.update(DATABASE_URL="sqlite://", STUDYMATE_PUBLIC="0", STUDYMATE_AI_PROVIDER="demo",
                  STUDYMATE_AI_EMBEDDED_WORKER="0")
from app.db import Base
from app.models import (Attempt, Event, Grade, Mistake, PlanVersionRow, QuestionVersion,
                        Receipt, ReviewTask)
from app.planning.models import ConfirmRequest, DraftCreateRequest
from app.planning.store import PlanStore
from app.practice.api import Submission, submit
from app.practice.revisions import revise_grade
from app.reports.service import capture_week, read_snapshot
from app.review.api import ReviewAction, act
from app.review.facts import weekly_facts
from app.review.progress import rebuild_open_task
from app.seed import issue_session, seed
from experiments.p04.replay import ROOT, start_server, stop_server, wait_ready

USER, COURSE = "demo-a", "sample-course"
SUBMIT = "/api/practice/submissions"
ACTIVE = "/api/courses/sample-course/active-plan"
WEEK = date(2026, 12, 14)
NEXT = WEEK + timedelta(weeks=1)
SH = ZoneInfo("Asia/Shanghai")


def body(n=1, answer="C"):
    return dict(courseId=COURSE, practiceId="demo-a-practice", questionVersionId=f"sample-v{n}",
                submissionId=f"p04-s{n}", answer=answer)


def counts(db):
    result = {m.__tablename__: db.scalar(select(func.count()).select_from(m))
              for m in (Attempt, Grade, Receipt, Mistake, ReviewTask, Event, PlanVersionRow)}
    result["open"] = db.scalar(select(func.count()).select_from(ReviewTask)
                               .where(ReviewTask.status == "open"))
    return result


@contextmanager
def service(url, token):
    process, base = start_server({**os.environ, "DATABASE_URL": url})
    try:
        with httpx.Client(base_url=base, cookies={"session": token}, trust_env=False, timeout=20) as c:
            wait_ready(c, process)
            yield c
    finally:
        stop_server(process)


def checked(response, status=200):
    assert response.status_code == status, (response.status_code, response.text[:500])
    return response.json()


def plans(c, engine):
    today = datetime.now(SH).date()
    monday = today + timedelta(days=7 - today.weekday())
    goal = {"examDate": (monday + timedelta(days=28)).isoformat(), "scope": ["sample-topic"],
            "weeklyBudgetHours": 5, "targetScore": 88,
            "availability": [{"weekday": 0, "start": "20:00", "end": "21:30"}]}
    history = []

    def draft():
        data = checked(c.post("/api/courses/sample-course/plan-drafts",
                              json={"weekStart": monday.isoformat(), "goal": goal,
                                    "contentItems": [{"topic": "sample-topic", "kind": "weak",
                                                      "estimatedMinutes": 30}]}), 201)
        assert data["draftRevision"] == 1
        return "/api/plan-drafts/" + data["draftId"]

    def confirm(path, revision, base, key, status, active):
        r = c.post(path + "/confirm", headers={"If-Match": str(revision)},
                   json=dict(planVersionId=base, expectedVersion=base, submissionId=key))
        data = checked(r, status)
        with Session(engine) as db:
            versions = list(db.scalars(select(PlanVersionRow.id).order_by(PlanVersionRow.id)))
        assert versions == list(range(1, active + 1))
        if active:
            assert checked(c.get(ACTIVE))["planVersionId"] == active
        history.append(dict(key=key, ifMatch=revision, expectedVersion=base, http=r.status_code,
                            versions=versions, returned=data.get("planVersionId"),
                            replay=data.get("replay"), error=data.get("detail", {}).get("code")))
        return data

    first = draft()
    changed = checked(c.patch(first, json={"goal": {**goal, "targetScore": 90}},
                              headers={"If-Match": "1"}))
    assert changed["draftRevision"] == 2
    confirm(first, 1, None, "old-match", 412, 0)
    created = confirm(first, 2, None, "first", 201, 1)
    second, stale = draft(), draft()
    confirm(second, 1, 1, "second", 201, 2)
    conflict = confirm(stale, 1, 1, "old-base", 409, 2)
    assert conflict["detail"]["code"] == "E_PLAN_VERSION_CONFLICT"
    replay = confirm(first, 2, None, "first", 201, 2)
    assert replay == {**created, "replay": True}
    confirm(second, 1, 2, "repeat", 409, 2)
    return {"draftRevision": [1, changed["draftRevision"]], "confirmations": history}


def http_cases(out):
    with tempfile.TemporaryDirectory(prefix="p04-") as folder, ExitStack() as stack:
        url = "sqlite:///" + (Path(folder) / "probe.db").as_posix()
        engine = create_engine(url)
        stack.callback(engine.dispose)
        Base.metadata.create_all(engine)
        with Session(engine) as db, db.begin():
            seed(db)
            token = issue_session(db, USER)

        def state():
            with Session(engine) as db:
                receipt = db.get(Receipt, (USER, body()["submissionId"]))
                attempt = db.scalar(select(Attempt))
                return dict(rows=counts(db), reviews=task_states(db), receipt=receipt.result if receipt else None,
                            answer=attempt.answer if attempt else None,
                            grades=[dict(revision=g.revision, score=g.score) for g in db.scalars(select(Grade))])

        with service(url, token) as c:
            before = state()
            assert not any(before["rows"].values())
            with c.stream("POST", SUBMIT, json=body()) as response:
                assert response.status_code == 200  # discard the body without consuming it
            committed = state()
            retry = checked(c.post(SUBMIT, json=body()))
            after = state()
            assert committed == after and retry == committed["receipt"]
            assert all(v == (0 if k == "plan_versions" else 1) for k, v in after["rows"].items())
            out["R01"] = dict(before=before, discardedBodyStatus=response.status_code,
                              committed=committed, retry=retry, after=after)
            conflict = c.post(SUBMIT, json=body(answer="A"))
            detail = checked(conflict, 409)
            unchanged = state()
            assert unchanged == after and after["answer"] == "C"
            out["R02"] = dict(before=after, attempted="A", http=conflict.status_code,
                              rejected=detail, after=unchanged)
            out["R04"] = plans(c, engine)
            active, persisted = checked(c.get(ACTIVE)), state()
        with service(url, token) as c:
            restored, new_state = checked(c.get(ACTIVE)), state()
            assert restored == active and restored["planVersionId"] == 2 and restored["tasks"]
            assert new_state == persisted
            retry = checked(c.post(SUBMIT, json=body()))
            assert retry == persisted["receipt"] and state() == persisted
            out["R08"] = dict(before=persisted, beforePlan=active["planVersionId"], after=new_state,
                              afterPlan=restored["planVersionId"], fullPlanEqual=active == restored,
                              planTasks=len(restored["tasks"]),
                              afterRetry=state())


class Clock(datetime):
    @classmethod
    def day(cls, day):
        cls.instant = datetime(2026, 12, day, 12, tzinfo=SH)

    @classmethod
    def now(cls, tz=None):
        return cls.instant.astimezone(tz)


@contextmanager
def fixture():
    # Control only the timestamps used by these domain functions in this process.
    engine = create_engine("sqlite://")
    with ExitStack() as stack:
        stack.callback(engine.dispose)
        Base.metadata.create_all(engine)
        db = stack.enter_context(Session(engine))
        seed(db)
        db.commit()
        for module in ("practice.api", "review.api", "practice.revisions", "reports.service"):
            stack.enter_context(patch("app." + module + ".datetime", Clock))
        Clock.day(18)
        yield db


def snapshot(s):
    return dict(week=s.week_start.isoformat(), version=s.version, dataRevision=s.data_revision,
                id=s.aggregate_id, previous=s.supersedes_aggregate_id,
                verified=s.verified.model_dump(), review=s.review.model_dump())


def task_states(db):
    return [dict(id=t.id, topic=t.knowledge_point, status=t.status, streak=t.streak,
                 original=t.original_due.isoformat(), due=t.due.isoformat())
            for t in db.scalars(select(ReviewTask).order_by(ReviewTask.id))]


def make_draft(store, tasks, revision):
    demands = [dict(taskId=t["id"], topic=t["topic"], dueDate=t["due"], originalDueDate=t["original"])
               for t in tasks if t["status"] == "open"]
    goal = dict(examDate=NEXT + timedelta(days=28), scope=sorted({d["topic"] for d in demands}),
                weeklyBudgetHours=5, availability=[{"weekday": 0, "start": "18:00", "end": "21:00"}])
    payload = DraftCreateRequest(weekStart=NEXT, goal=goal, reviewDemands=demands, dataRevision=str(revision))
    return store.create_draft(COURSE, payload)


def replay(db):
    # Only the isolated in-memory fixture. Keep the associated attempts/grades and original IDs.
    assert db.get_bind().url.database is None and db.get_bind().dialect.name == "sqlite"
    before = capture_week(db, USER, COURSE, WEEK)
    facts = weekly_facts(db, USER, COURSE, WEEK)
    tasks = task_states(db)
    store = PlanStore(db, USER)
    draft = make_draft(store, tasks, before.data_revision)
    store.confirm(draft.draft_id, ConfirmRequest(expectedVersion=None, submissionId="replay"), 1)
    plan = store.get_active(COURSE)
    assert plan.plan_version_id == 1 and sum(t.kind == "review" for t in plan.tasks) == 4
    rows = counts(db)
    table = Event.__table__
    events = [dict(e) for e in db.execute(select(table).order_by(table.c.id)).mappings()]
    assert len(events) == 8
    db.execute(table.delete())
    order, duplicates = [], []
    for event in events[::-1] + events[::2] + events[1::2]:
        try:
            with db.begin_nested():
                db.execute(table.insert().values(**event))
            order.append(event["id"])
        except IntegrityError as err:
            if "UNIQUE constraint failed: learning_events.id" not in str(err.orig):
                raise
            duplicates.append(event["id"])
    assert order == [e["id"] for e in reversed(events)] and sorted(duplicates) == sorted(order)
    # Invalidate derived fields so equality requires actual reconstruction, even for postponed dates.
    for task in db.scalars(select(ReviewTask).where(ReviewTask.status == "open")):
        task.streak, task.due = 4, WEEK
    db.flush()
    assert task_states(db) != tasks
    for topic in sorted({t["topic"] for t in tasks}):
        rebuild_open_task(db, USER, COURSE, topic)
    db.commit()
    after = capture_week(db, USER, COURSE, WEEK)
    new_facts = weekly_facts(db, USER, COURSE, WEEK)
    assert facts == new_facts and before == after and tasks == task_states(db) and rows == counts(db)
    regenerated = make_draft(store, task_states(db), after.data_revision)
    assert regenerated.tasks == plan.tasks and regenerated.uncovered == plan.uncovered
    assert store.get_active(COURSE) == plan
    return dict(order=order, duplicateKeysRejected=duplicates, kinds=[e["kind"] for e in events],
                confirmedPlan=plan.model_dump(mode="json"), regeneratedTasksEqual=True, activeUnchanged=True,
                before=dict(rows=rows, tasks=tasks, report=snapshot(before)),
                after=dict(rows=counts(db), tasks=task_states(db), report=snapshot(after)),
                factsEqual=facts == new_facts, fullSnapshotEqual=before == after)


def prepare_postponement(db):
    ids = [submit(Submission(**body(n, a)), db, USER)["reviewTaskId"]
           for n, a in [(1, "C"), (3, "A"), (4, "B"), (6, ["A"])]]
    assert len(set(ids)) == 4
    Clock.day(20)
    for key in ids[:3]:
        act(key, ReviewAction(action="complete"), db, USER)
    before = capture_week(db, USER, COURSE, WEEK)
    before_rows = counts(db)
    act(ids[-1], ReviewAction(action="postpone", due=date(2026, 12, 22)), db, USER)
    return ids, before, before_rows


def postpone(out):
    with fixture() as db:
        ids, before, before_rows = prepare_postponement(db)
        after = capture_week(db, USER, COURSE, WEEK)
        after_rows = counts(db)
        Clock.day(22)
        following = capture_week(db, USER, COURSE, NEXT)
        assert {r.task_id for r in following.reviews}.isdisjoint(ids) and following.review.due == 3
        act(ids[-1], ReviewAction(action="complete"), db, USER)
        late = capture_week(db, USER, COURSE, WEEK)
        records = []
        for s in (before, after, late):
            assert (s.review.completed, s.review.due, s.review.percent) == (3, 4, 75)
            record = next(r for r in s.reviews if r.task_id == ids[-1])
            assert record.original_due == date(2026, 12, 19)
            assert record.due == date(2026, 12, 19 if s is before else 22)
            records.append(dict(report=snapshot(s), task=record.model_dump(mode="json")))
        out["R05"] = dict(before=dict(rows=before_rows, **records[0]), after=dict(rows=after_rows, **records[1]),
                          afterLateCompletion=dict(rows=counts(db), **records[2]),
                          nextWeek=snapshot(following), nextIds=[r.task_id for r in following.reviews])


def correction(out):
    with fixture() as db:
        original = submit(Submission(**body()), db, USER)
        Clock.day(20)
        first = capture_week(db, USER, COURSE, WEEK)
        old_facts = weekly_facts(db, USER, COURSE, WEEK)
        start = counts(db)
        Clock.day(17)  # an earlier business timestamp, inserted after the first cutoff
        submit(Submission(**body(2, "B")), db, USER)
        Clock.day(21)
        second = capture_week(db, USER, COURSE, WEEK)
        middle = counts(db)
        db.add(QuestionVersion(id="probe-correction", course_id=COURSE, root_version_id="sample-v1",
                               kind="single", knowledge_point="sample-topic", verification="verified",
                               answer="C"))
        db.flush()
        revise_grade(db, user=USER, attempt_id=original["attemptId"], corrected_version_id="probe-correction",
                     expected_revision=1, reason="synthetic answer-key correction for P04")
        db.commit()
        third = capture_week(db, USER, COURSE, WEEK)
        end = counts(db)
        facts = weekly_facts(db, USER, COURSE, WEEK)
        assert [(s.version, s.verified.earned, s.verified.possible, s.review.due)
                for s in (first, second, third)] == [(1, 0, 1, 1), (2, 1, 2, 1), (3, 2, 2, 0)]
        assert (start["open"], middle["open"], end["open"], end["mistakes"]) == (1, 1, 0, 0)
        assert db.get(ReviewTask, original["reviewTaskId"]).status == "withdrawn"
        assert sorted(a["revision"] for a in facts["attempts"]) == [1, 2] and not facts["reviews"]
        assert second.supersedes_aggregate_id == first.aggregate_id
        assert third.supersedes_aggregate_id == second.aggregate_id
        assert all(read_snapshot(db, USER, s.aggregate_id) == s for s in (first, second))
        assert weekly_facts(db, USER, COURSE, WEEK, data_revision=first.data_revision) == old_facts
        assert db.get(Receipt, (USER, body()["submissionId"])).result == original
        events = [dict(id=e.id, kind=e.kind, utc=e.occurred_at.isoformat())
                  for e in db.scalars(select(Event).order_by(Event.id))]
        assert events[1]["utc"] < events[0]["utc"]
        out["R06"] = dict(before=dict(rows=start, report=snapshot(first)), events=events,
                          late=dict(rows=middle, report=snapshot(second)),
                          corrected=dict(rows=end, report=snapshot(third), tasks=task_states(db)),
                          gradeRevisions=facts["attempts"], historicalSnapshotsEqual=True,
                          historicalFactsEqual=True, originalReceiptEqual=True)


def main():
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = dict(started=datetime.now(SH).isoformat(), python=platform.python_version(),
               sqlite=sqlite3.sqlite_version, commit=subprocess.check_output(
                   ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip())
    http_cases(out)
    postpone(out)
    correction(out)
    with fixture() as db:
        prepare_postponement(db)
        out["R07"] = replay(db)
    out["finished"] = datetime.now(SH).isoformat()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("Passed R01 R02 R04 R05 R06 R07 R08")


if __name__ == "__main__":
    main()

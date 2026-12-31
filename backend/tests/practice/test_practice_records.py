from datetime import datetime, timedelta

from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.models import Event, QuestionVersion, ReviewTask
from app.practice.flags import pending_reports
from app.review.facts import weekly_facts, SHANGHAI
from tests.study.test_study import study, submission

ROOT = "/api/practice"
COURSE = "sample-course"
REVIEWS = "/api/reviews?courseId=" + COURSE
HISTORY = ROOT + "/assessments?courseId=" + COURSE


def answer(c, identifier, number=14, **args):
    body = submission(submissionId=identifier, questionVersionId=f"sample-v{number}", **args)
    response = c.post(ROOT + "/submissions", json=body)
    assert response.status_code == 200, response.text
    return ROOT + "/attempts/" + response.json()["attemptId"]


def facts(engine, revision=None):
    today = datetime.now(SHANGHAI).date()
    with Session(engine) as db:
        return weekly_facts(db, "demo-a", COURSE, today - timedelta(days=today.weekday()), data_revision=revision)


def test_assessment_retry_change_and_historical_facts(study):
    c, engine, tokens = study
    c.cookies.set("session", tokens[0])
    path = answer(c, "first") + "/assessment"
    before = facts(engine)
    request = {"value": "需要复习", "revision": 0}
    first = c.put(path, json=request)
    assert first.status_code == 200, first.text
    assert c.put(path, json=request).json() == first.json()
    assert c.get(HISTORY).json()[0]["value"] == "需要复习"
    assert c.get(REVIEWS).json()[0]["taskId"] == first.json()["reviewTaskId"]
    current = facts(engine)
    assert current["attempts"][0]["selfAssessment"] == "需要复习"
    assert current["attempts"][0]["score"] is None
    assert facts(engine, before["dataRevision"]) == before
    assert c.put(path, json={"value": "掌握", "revision": 0}).status_code == 409
    assert c.put(path, json={"value": "掌握", "revision": 1}).status_code == 200
    assert c.get(REVIEWS).json() == []
    assert facts(engine, current["dataRevision"]) == current
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Event).where(Event.kind == "shortAssessed")) == 2
        assert db.scalar(select(ReviewTask.status)) == "withdrawn"


def test_shared_task_not_cancelled(study):
    c, _, tokens = study
    c.cookies.set("session", tokens[0])
    a, b = [answer(c, k) + "/assessment" for k in ("a", "b")]
    for path in (a, b):
        assert c.put(path, json={"value": "需要复习", "revision": 0}).status_code == 200
    tasks = c.get(REVIEWS).json()
    assert len(tasks) == 1
    c.put(a, json={"value": "掌握", "revision": 1})
    assert c.get(REVIEWS).json() == tasks
    answer(c, "wrong", 3)
    c.put(b, json={"value": "部分掌握", "revision": 1})
    assert c.get(REVIEWS).json() == tasks


def test_private_records_and_invalid_input(study):
    c, _, tokens = study
    assert c.get(HISTORY).status_code == 401
    c.cookies.set("session", tokens[0])
    path = answer(c, "short")
    request = {"revision": 0, "value": "部分掌握"}
    for item in (answer(c, "skipped", skipped=True, answer=None), answer(c, "objective", 2)):
        assert c.put(item + "/assessment", json=request).status_code == 422
    assert c.put(path + "/assessment", json={**request, "value": "ok"}).status_code == 422
    assert c.put(path + "/assessment", json=request).status_code == 200
    c.cookies.set("session", tokens[1])
    assert c.get(HISTORY).json() == []
    assert c.put(path + "/assessment", json=request).status_code == 404
    assert c.put(path + "/question", json={"action": "check"}).status_code == 404
    assert c.get(ROOT + "/assessments?courseId=demo-a-course").status_code == 404


def test_question_pause_is_personal_and_reversible(study):
    c, engine, tokens = study
    c.cookies.set("session", tokens[0])
    path = answer(c, "first", 1, answer="A") + "/question"
    preview = ROOT + "/preview?courseId=" + COURSE
    def question():
        return next(q for q in c.get(preview).json()["questions"] if q["questionVersionId"] == "sample-v1")
    checked = c.put(path, json={"action": "check"}).json()
    assert checked["checkedBy"] == "demo-a" and checked["checkedAt"] == question()["checkedAt"]
    assert c.put(path, json={"action": "check"}).json() == checked
    old = facts(engine)
    assert c.put(path, json={"action": "report", "reason": " "}).status_code == 422
    report = {"action": "report", "reason": "选项有误"}
    assert c.put(path, json=report).json()["paused"]
    assert question()["paused"]
    with Session(engine) as db:
        assert [p["reason"] for p in pending_reports(db)] == ["选项有误"]
    assert c.post(ROOT + "/submissions", json=submission(submissionId="new")).status_code == 409
    assert c.post(ROOT + "/submissions", json=submission(answer="A")).status_code == 200
    assert facts(engine)["attempts"] == []
    assert facts(engine, old["dataRevision"]) == old
    c.cookies.set("session", tokens[1])
    assert "checkedAt" not in question() and not question().get("paused")
    c.cookies.set("session", tokens[0])
    assert not c.put(path, json={"action": "restore"}).json()["paused"]
    assert facts(engine)["attempts"] == old["attempts"]
    with Session(engine) as db:
        assert not pending_reports(db)
        assert db.get(QuestionVersion, "sample-v1").verification == "verified"


def test_paused_question_not_used_in_review(study):
    c, _, tokens = study
    c.cookies.set("session", tokens[0])
    answer(c, "wrong", 1)
    task = c.get(REVIEWS).json()[0]["taskId"]
    path = answer(c, "later", 2, answer="B")
    c.put(path + "/question", json={"action": "report", "reason": "wrong source"})
    assert c.post(f"/api/reviews/{task}/actions", json={
        "action": "complete", "attemptId": path.split("/")[-1]}).status_code == 409
    assert c.get(REVIEWS).json()[0]["status"] == "open"


def test_personal_week_summary_separates_redos_references_and_short_answers(study):
    c, engine, tokens = study
    path = ROOT + "/week?courseId=sample-course"
    assert c.get(path).status_code == 401
    c.cookies.set("session", tokens[0])
    assert c.get(ROOT + "/week?courseId=demo-b-course").status_code == 404
    assert c.get(path).json()["verified"]["percent"] is None
    with Session(engine) as db, db.begin():
        for q in ("sample-v3", "sample-v4"):
            db.get(QuestionVersion, q).verification = "aiUnverified"
    first = answer(c, "one", 1, answer="A")
    answer(c, "two", 2)
    answer(c, "redo", 1, redoOf=first.split("/")[-1])
    answer(c, "three", 3, answer="B")
    answer(c, "four", 4)
    answer(c, "blank", 5, answer=None, skipped=True)
    short = answer(c, "short")
    c.put(short + "/assessment", json={"value": "掌握", "revision": 0})
    report = c.get(path).json()
    assert report["verified"] == {"correct": 1, "earned": 1, "maximum": 2, "percent": 50}
    assert report["reference"] == report["verified"]
    assert report["assessments"]["掌握"] == 1
    assert report["skipped"] == report["redos"] == 1
    assert report["unassessed"] == 0
    assert report["weekStart"] == facts(engine)["weekStart"]
    assert "attempts" not in report
    c.cookies.set("session", tokens[1])
    other = c.get(path).json()
    assert other["verified"]["maximum"] == other["due"] == 0


def test_assessment_preserves_shared_task_after_key_correction(study):
    from app.practice.revisions import revise_grade
    c, engine, tokens = study
    c.cookies.set("session", tokens[0])
    wrong = answer(c, "wrong", 3, answer="A")
    short = answer(c, "short")
    record = c.put(short + "/assessment", json={"value": "需要复习", "revision": 0}).json()
    with Session(engine) as db, db.begin():
        db.add(QuestionVersion(id="v3-fixed", root_version_id="sample-v3", course_id=COURSE,
                               knowledge_point="函数与极限", verification="teamVerified", kind="single", answer="A"))
        db.flush()
        revise_grade(db, user="demo-a", attempt_id=wrong.split("/")[-1], corrected_version_id="v3-fixed",
                     expected_revision=1, reason="synthetic key correction")
    assert c.get(REVIEWS).json()[0]["taskId"] == record["reviewTaskId"]
    c.put(short + "/assessment", json={"value": "掌握", "revision": 1})
    assert not c.get(REVIEWS).json()


def test_private_course_report_does_not_enter_team_queue(study):
    from app.models import Practice, PracticeItem
    c, engine, tokens = study
    c.cookies.set("session", tokens[0])
    with Session(engine) as db, db.begin():
        db.add(Practice(id="mine", user_id="demo-a", course_id="demo-a-course"))
        db.add(QuestionVersion(id="private", course_id="demo-a-course", knowledge_point="private-topic",
                               kind="single", verification="aiUnverified", answer="A"))
        db.flush()
        db.add(PracticeItem(practice_id="mine", question_id="private"))
    result = c.post(ROOT + "/submissions", json=submission(
        practiceId="mine", courseId="demo-a-course", questionVersionId="private")).json()
    assert result["category"] == "reference"
    path = ROOT + "/attempts/" + result["attemptId"] + "/question"
    assert c.put(path, json={"action": "report", "reason": "personal"}).json()["paused"]
    with Session(engine) as db:
        assert not pending_reports(db)


def test_self_assessment_commit_failure_is_atomic(study, monkeypatch):
    c, engine, tokens = study
    c.cookies.set("session", tokens[0])
    path = answer(c, "short") + "/assessment"

    def fail(session):
        session.flush()
        raise RuntimeError("simulated write failure")

    with monkeypatch.context() as patch:
        patch.setattr(Session, "commit", fail)
        assert c.put(path, json={"value": "需要复习", "revision": 0}).status_code == 500
    assert c.get(HISTORY).json()[0]["revision"] == 0
    assert c.get(REVIEWS).json() == []

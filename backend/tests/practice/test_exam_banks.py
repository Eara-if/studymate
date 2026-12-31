from collections import Counter
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.db import Base
from app.models import Course, Practice, PracticeItem, QuestionVersion, User
from app.practice.grading import grade_question
from app.seed import EXAM_BANKS, ensure_practice, seed_catalog
from tests.courses.test_catalog import catalog


PREVIEW = "/api/practice/preview?courseId="
SUBMIT = "/api/practice/submissions"


@pytest.mark.parametrize("answer,score", [
    ("-16", 1), ("−16", 1), ("－16.0", 1), ("16", 0), ("−−16", 0), ("-16 μJ", 0),
])
def test_numeric_minus_signs(answer, score):
    question = QuestionVersion(kind="fill", verification="verified", answer={"value": "-16"})
    assert grade_question(question, answer, False) == ("verified", score, 1)


def test_exam_coverage_and_keys():
    ds, physics = EXAM_BANKS["data-structures"], EXAM_BANKS["physics"]
    assert Counter(q.source["year"] for q in ds) == {year: 4 for year in range(2009, 2027)}
    assert len({(q.source["year"], q.source["number"]) for q in ds}) == len(ds)
    assert len(physics) == 36
    assert len({q.topic for q in physics}) == 6
    assert len({q.id for q in ds + physics}) == len({q.stem for q in ds + physics}) == len(ds + physics)
    for bank in (ds, physics):
        # Every topic has another question for an independent review.
        assert min(Counter(q.topic for q in bank).values()) >= 2
        for q in bank:
            assert q.explanation and q.source["number"] and q.source["url"].startswith("https://")
            if q.kind == "fill":
                assert Decimal(q.answer).is_finite()
            else:
                assert len(set(q.options)) == len(q.options) == (2 if q.kind == "trueFalse" else 4)
                letters = q.answer if q.kind == "multiple" else [q.answer]
                assert len(letters) == len(set(letters))
                assert set(letters) <= set("ABCD"[:len(q.options)])


def test_catalog_backfills_existing_accounts_and_preserves_versions():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db, db.begin():
        db.add(User(id="existing"))
        db.add(Course(id="data-structures", title="数据结构"))
        db.flush()
        db.add(Practice(id="existing-ds", user_id="existing", course_id="data-structures"))
        seed_catalog(db)
        key = EXAM_BANKS["data-structures"][0].id
        db.get(QuestionVersion, key).prompt = {"stem": "previous version"}
        db.delete(db.get(PracticeItem, ("existing-ds", key)))
        seed_catalog(db)
        ensure_practice(db, "existing")
        assert db.get(QuestionVersion, key).prompt == {"stem": "previous version"}
        assert db.get(PracticeItem, ("existing-ds", key))
        assert db.scalar(select(func.count()).select_from(Practice)) == 3
        assert db.scalar(select(func.count()).select_from(PracticeItem)) == 15 + 72 + 36 + 54
        for bank in EXAM_BANKS.values():
            for item in bank:
                q = db.get(QuestionVersion, item.id)
                answer = item.answer if item.kind != "fill" else str(Decimal(item.answer) * Decimal("1.0"))
                assert grade_question(q, answer, False) == ("verified", 1, 1)
    engine.dispose()


@pytest.mark.parametrize("course", EXAM_BANKS)
def test_new_and_existing_users_answer_and_review_independently(catalog, course):
    client, tokens = catalog
    url = PREVIEW + course
    existing = client.get(url).json()
    response = client.post("/api/accounts/register", json={
        "username": "exam_student", "nickname": "复习", "password": "test practice password"})
    assert response.status_code == 201
    bank = client.get(url).json()
    assert bank["questions"] == existing["questions"]
    assert bank["practiceId"] != existing["practiceId"]
    items = EXAM_BANKS[course]
    questions = {q["questionVersionId"]: q for q in bank["questions"]}
    from app.practice.banks.tutorials import questions as tutorial_questions
    assert set(questions) == {q.id for q in items} | {key for key, *_ in tutorial_questions(course)}
    for q in items:
        preview = questions[q.id]
        assert preview["source"] == q.source
        assert "answer" not in preview and "explanation" not in preview

    item = next(q for q in items if q.kind == "single")
    wrong = "A" if item.answer != "A" else "B"
    body = dict(courseId=course, practiceId=bank["practiceId"], questionVersionId=item.id)
    result = client.post(SUBMIT, json=dict(body, submissionId="wrong", answer=wrong)).json()
    assert result["score"] == 0
    review = client.get(url + "&reviewTaskId=" + result["reviewTaskId"]).json()["questions"]
    assert len(review) == 1 and review[0]["topic"] == item.topic
    assert review[0]["questionVersionId"] != item.id
    feedback = "/api/practice/attempts/" + result["attemptId"] + "/feedback"
    assert client.get(feedback).json() == {"reference": item.answer, "explanation": item.explanation}
    skipped = client.post(SUBMIT, json=dict(body, submissionId="skip", skipped=True)).json()
    assert client.get("/api/practice/attempts/" + skipped["attemptId"] + "/feedback").json() == {"reference": None}
    client.post("/api/session", json={"token": tokens[0]})
    assert client.get(feedback).status_code == 404
    assert client.post(SUBMIT, json=dict(body, submissionId="other", answer=item.answer)).status_code == 404
    assert client.get(url).json() == existing

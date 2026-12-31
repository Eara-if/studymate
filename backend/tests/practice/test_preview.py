from collections import Counter
from tests.courses.test_catalog import catalog


def test_preview_and_feedback(catalog):
    c, tokens = catalog
    path = "/api/practice/preview?courseId="
    assert c.get(path + "demo-b-course").status_code == 404
    assert c.get(path + "demo-a-course").json()["questions"] == []
    data = c.get(path + "sample-course").json()
    questions = data["questions"]
    assert len({q["questionVersionId"] for q in questions}) == 33
    assert Counter(q["type"] for q in questions) == dict(single=22, multiple=3, fill=3, trueFalse=3, short=2)
    assert all("answer" not in q for q in questions)
    result = c.post("/api/practice/submissions", json={
        "courseId": "sample-course", "practiceId": data["practiceId"],
        "questionVersionId": "sample-v1", "answer": "B", "submissionId": "first",
    }).json()
    assert result["score"] == 0 and result["reviewTaskId"]
    url = "/api/practice/attempts/" + result["attemptId"] + "/feedback"
    assert c.get(url).json()["reference"] == "A"
    assert any(q["recent"] for q in c.get(path + "sample-course").json()["questions"])
    c.post("/api/session", json={"token": tokens[1]})
    assert c.get(url).status_code == 404

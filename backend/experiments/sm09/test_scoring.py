import pytest

from .lab import fixtures
from .quality import review_template, score


def report(provider="DeepSeek"):
    return {"runId": "synthetic-validation-only", "kind": "quality", "provider": {"name": provider},
            "cases": [{"caseId": case["id"], "result": {"status": "succeeded"}} for case in fixtures()["quality"]]}


def review_for(document, reviewer):
    review = review_template(document, reviewer)
    for row in review["ratings"]:
        for key, value in row.items():
            if value is None:
                row[key] = True
    return review


def test_missing_independent_review_and_demo_results_cannot_pass():
    demo = report("localDemo")
    assert score(demo, [review_for(demo, "a"), review_for(demo, "b")])["decision"] == "notApplicable"
    document = report()
    assert score(document, [review_for(document, "a")])["decision"] == "pending"
    with pytest.raises(ValueError, match="distinct reviewer"):
        score(document, [review_for(document, "a"), review_for(document, "A")])


def test_threshold_counts_are_independent_and_failed_generation_does_not_count():
    document = report()
    document["cases"][0]["result"]["status"] = "failed"
    reviews = [review_for(document, person) for person in ("a", "b")]
    for review in reviews:
        review["ratings"][1]["accurate"] = False
        review["ratings"][2]["sourceSupported"] = False
    result = score(document, reviews)
    assert result["groups"]["G"] == {"total": 20, "minimum": 18, "accurate": 18, "sourceSupported": 18}
    assert result["decision"] == "passed"
    for review in reviews:
        review["ratings"][3]["sourceSupported"] = False
    assert score(document, reviews)["decision"] == "failed"


def test_disagreement_requires_documented_adjudication():
    document = report()
    a, b = (review_for(document, person) for person in ("a", "b"))
    b["ratings"][0]["accurate"] = False
    result = score(document, [a, b])
    assert result["decision"] == "pending" and result["disagreements"] == ["G01"]
    resolution = {"runId": document["runId"], "decisions": [
        {"caseId": "G01", "accurate": False, "sourceSupported": True, "notes": "复核后确认答案与资料不符"},
    ]}
    result = score(document, [a, b], resolution)
    assert result["adjudicatedCases"] == ["G01"] and result["groups"]["G"]["accurate"] == 19

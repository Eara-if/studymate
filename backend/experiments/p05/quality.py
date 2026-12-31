"""Capture model output and aggregate separately submitted human assessments."""
from collections import defaultdict
from time import perf_counter

from sqlalchemy.orm import Session

from app.ai.models import AiJob
from app.ai.router import get_candidates
from app.ai.service import change_consent, job_view, queue_job
from app.ai.worker import process_one
from app.ai.provider import provider_identity
from app.models import User
from fastapi import Response

from .lab import OWNER, add_document, evidence, fixtures, job_input, laboratory, now, provider

GROUP_SIZES = {"G": 20, "E": 20, "L": 10}
LIMIT_REVIEWER = "sm09-limit-review"


def quality(mode, *, adapter=None):
    data = fixtures()
    adapter = adapter or provider(mode)
    records = []
    with laboratory(data) as engine:
        with Session(engine) as db:
            db.add(User(id=LIMIT_REVIEWER))
            db.flush()
            limit_sources = {key for case in data["quality"] if case["id"].startswith("L")
                             for key in case["materials"]}
            for key in sorted(limit_sources):
                add_document(db, LIMIT_REVIEWER, f"limit-{key}", data["materials"][key])
            db.commit()
            consents = {user: change_consent(db, user, True, now(), provider_name=adapter.name)
                        for user in (OWNER, LIMIT_REVIEWER)}
        for case in data["quality"]:
            owner = LIMIT_REVIEWER if case["id"].startswith("L") else OWNER
            sources = {(f"limit-{key}" if owner == LIMIT_REVIEWER else key):
                       {**data["materials"][key], "fixtureMaterialId": key} for key in case["materials"]}
            consent = consents[owner]
            request = job_input({**case, "materials": list(sources)}, consent.consent_id, consent.version)
            started = perf_counter()
            with Session(engine) as db:
                job_id = queue_job(db, owner, request, adapter, now())
            process_one(engine, adapter)
            elapsed_ms = round((perf_counter() - started) * 1000, 2)
            with Session(engine) as db:
                job = db.get(AiJob, job_id)
                view = job_view(db, job).model_dump(mode="json", by_alias=True)
                candidates = get_candidates(job_id, db, owner, Response()) if job.status == "succeeded" else None
                records.append({"caseId": case["id"], "input": {
                    "purpose": request.purpose, "terms": case["terms"], "questionType": case.get("questionType"),
                    "materialVersionIds": request.material_version_ids,
                }, "materials": sources, "reference": case["reference"], "expectedPages": case["expectedPages"],
                    "httpIndependentElapsedMs": elapsed_ms, "result": view, "candidates": candidates,
                    "usage": job.usage, "answerAssessment": "pendingReview"})
    return {**evidence("quality", data), "provider": provider_identity(adapter), "cases": records}


def review_template(report, reviewer):
    check_quality_report(report)
    if not reviewer.strip():
        raise ValueError("Reviewer identifier is required")
    return {"runId": report["runId"], "reviewer": reviewer.strip(), "ratings": [
        {"caseId": case["caseId"], "reportsGap": None, "notes": ""} if case["caseId"].startswith("L")
        else {"caseId": case["caseId"], "accurate": None, "sourceSupported": None, "notes": ""}
        for case in report["cases"]
    ]}


def check_quality_report(report):
    expected = {item["id"] for item in fixtures()["quality"]}
    ids = [row["caseId"] for row in report["cases"]]
    if report["kind"] != "quality" or len(ids) != 50 or set(ids) != expected:
        raise ValueError("Expected a complete SM-09 quality report with 50 distinct cases")


def score(report, reviews, resolution=None):
    check_quality_report(report)
    results = {case["caseId"]: case["result"] for case in report["cases"]}
    case_ids = set(results)
    people, votes = set(), defaultdict(list)
    for review in reviews:
        reviewer = review["reviewer"].strip().casefold()
        if review["runId"] != report["runId"] or not reviewer or reviewer in people:
            raise ValueError("Each review needs the same runId and a distinct reviewer")
        people.add(reviewer)
        seen = set()
        for row in review["ratings"]:
            case_id = row["caseId"]
            if case_id not in case_ids or case_id in seen:
                raise ValueError(f"Unknown or repeated review case {case_id}")
            seen.add(case_id)
            fields = ("reportsGap",) if case_id.startswith("L") else ("accurate", "sourceSupported")
            marks = {field: row.get(field) for field in fields}
            if any(value is not None and type(value) is not bool for value in marks.values()):
                raise ValueError(f"Expected boolean or null ratings for {case_id}")
            if all(value is not None for value in marks.values()):
                votes[case_id].append(marks)

    counts = {"G": {"accurate": 0, "sourceSupported": 0}, "E": {"accurate": 0, "sourceSupported": 0},
              "L": {"reportsGap": 0}}
    resolutions = {}
    if resolution is not None:
        if resolution["runId"] != report["runId"]:
            raise ValueError("Adjudication must refer to the evaluated run")
        for row in resolution["decisions"]:
            case_id = row["caseId"]
            ratings = votes[case_id]
            if (case_id not in case_ids or case_id in resolutions or len(ratings) < 2
                    or not any(rating != ratings[0] for rating in ratings[1:]) or not row["notes"].strip()):
                raise ValueError(f"Adjudication requires a documented disagreement for {case_id}")
            marks = {field: row.get(field) for field in ratings[0]}
            if any(type(value) is not bool for value in marks.values()):
                raise ValueError(f"Adjudication requires boolean ratings for {case_id}")
            resolutions[case_id] = marks

    pending, disagreements = [], []
    for case_id in sorted(case_ids):
        ratings = votes[case_id]
        if len(ratings) < 2:
            pending.append(case_id)
        elif case_id not in resolutions and any(rating != ratings[0] for rating in ratings[1:]):
            disagreements.append(case_id)
        else:
            result = results[case_id]
            usable = result["status"] == "succeeded" or (
                case_id.startswith("L") and result.get("reason") in {"insufficientSources", "insufficientEvidence"}
            )
            for dimension, accepted in resolutions.get(case_id, ratings[0]).items():
                counts[case_id[0]][dimension] += usable and accepted
    by_group = {group: {"total": GROUP_SIZES[group], "minimum": 9 if group == "L" else 18, **values}
                for group, values in counts.items()}
    coverage = not (pending or disagreements)
    thresholds = all(value >= by_group[group]["minimum"]
                     for group, dimensions in counts.items() for value in dimensions.values())
    real_provider = report["provider"]["name"] == "DeepSeek"
    decision = "notApplicable" if not real_provider else (
        "pending" if not coverage else "passed" if thresholds else "failed")
    return {**evidence("qualityScore", fixtures()), "sourceRunId": report["runId"],
            "provider": report["provider"], "reviewerCount": len(people), "groups": by_group,
            "pendingCases": pending, "disagreements": disagreements, "adjudicatedCases": sorted(resolutions),
            "decision": decision}

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json

from fastapi import HTTPException, Response
from fastapi.testclient import TestClient
from fpdf import FPDF
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.ai.budget import month_of
from app.ai.models import AiJob, BudgetMonth, JobInput
from app.ai.provider import (
    DeepSeek, INPUT_LIMIT, LEASE_DURATION, OutcomeUnknown, Pricing, Reply, YUAN, get_provider, prepare,
)
from app.ai.router import get_candidates
from app.ai.service import (
    authorize_send, change_consent, claim, job_view, publish, queue_job, read_job, reconcile, record_reply,
)
from app.ai.sources import load_sources
from app.ai.worker import process_one
from app.db import Base, database
from app.main import app
from app.materials.api import remove
from app.materials.extract import extract
from app.models import Course, Grade, Material, MaterialVersion, QuestionVersion, User
from app.seed import issue_session

NOW = datetime(2026, 12, 15, 14, tzinfo=timezone.utc)


class FakeProvider:
    name = "fake"
    model = "structured-test"
    pricing = Pricing(YUAN, YUAN)

    def __init__(self, callback=None):
        self.calls = 0
        self.callback = callback

    def generate(self, request, prepared):
        self.calls += 1
        if self.callback:
            self.callback()
        ref = prepared.fragments[0].ref.fragment_id
        if request.purpose != "questionGeneration":
            data = {"items": [{"text": "A binary tree can have at most two children per node.",
                               "source_refs": [ref]}]}
        else:
            base = {"knowledge_point_ids": ["binary tree"], "source_refs": [ref]}
            questions = [
                ("single", "How many children at most?", "Two", ["Two", "Four"]),
                ("multiple", "Which numbers of children are possible?", ["Zero", "Two"],
                 ["Zero", "Two", "Four"]),
                ("fill", "A binary tree node can have ___ children at most.", "Two", []),
                ("true_false", "A node always has three children.", False, []),
                ("short", "Describe a binary tree node.", ["At most two children"], []),
            ]
            data = {"candidates": [
                {**base, "type": kind, "stem": stem, "answer_or_points": answer, "options": options}
                for kind, stem, answer, options in questions
            ]}
        return Reply(json.dumps(data), 120, 80, "synthetic-receipt")


@pytest.fixture
def study(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'sm06.sqlite'}")
    Base.metadata.create_all(engine)
    doc = FPDF()
    doc.add_page()
    doc.set_font("helvetica", size=12)
    doc.cell(text="A binary tree can have at most two children per node.")
    doc.add_page()
    data = bytes(doc.output())
    outcome, pages = extract("tree.pdf", data)
    with Session(engine) as db, db.begin():
        db.add_all([User(id="a"), User(id="b")])
        db.flush()
        db.add_all([Course(id="course-a", title="Trees", owner_id="a"),
                    Course(id="course-b", title="Algebra", owner_id="b"),
                    Course(id="course-other", title="Other", owner_id="a")])
        db.flush()
        for user in ("a", "b"):
            db.add(Material(id=f"material-{user}", owner_id=user, course_id=f"course-{user}",
                            filename="tree.pdf", content=next(iter(pages.values()))))
        db.flush()
        for user in ("a", "b"):
            db.add(MaterialVersion(id=f"version-{user}", material_id=f"material-{user}",
                                   revision=1, filename="tree.pdf", original=data,
                                   created_at=NOW, pages=pages, outcome=outcome))
    try:
        yield engine
    finally:
        engine.dispose()


def body(db, user="a", *, purpose="questionGeneration", key="first", provider_name="fake", now=NOW):
    consent = change_consent(db, user, True, now, provider_name=provider_name)
    fields = {"questionCount": 5, "typeCounts": {"single": 1, "multiple": 1, "fill": 1,
                                                "trueFalse": 1, "short": 1}} if purpose == "questionGeneration" else {}
    return JobInput(courseId=f"course-{user}", purpose=purpose, materialVersionIds=[f"version-{user}"],
                    knowledgePointIds=["binary tree"], consentId=consent.consent_id,
                    expectedConsentVersion=consent.version, submissionId=key, **fields)


def view(db, job_id, user="a"):
    return job_view(db, read_job(db, user, job_id))


def test_route_contract_and_success_from_real_pdf(study):
    assert "/api/ai/jobs" in app.openapi()["paths"]
    provider = FakeProvider()
    with Session(study) as db:
        request = body(db)
        job = queue_job(db, "a", request, provider, NOW)
        assert queue_job(db, "a", request, provider, NOW) == job
        with pytest.raises(HTTPException, match="409"):
            queue_job(db, "a", request.model_copy(update={"knowledge_point_ids": ["different"]}), provider, NOW)
        assert view(db, job).model_dump(by_alias=True)["status"] == "queued"
    assert process_one(study, provider, lambda: NOW)
    assert not process_one(study, provider, lambda: NOW)
    with Session(study) as db:
        result = view(db, job)
        assert (result.status, result.usage_status, result.completion_kind) == ("succeeded", "settled", "complete")
        assert result.verification_status == "aiUnverified"
        assert result.actual_composition == {"single": 1, "multiple": 1, "fill": 1, "trueFalse": 1, "short": 1}
        assert result.failed_pages == [2]
        assert result.source_refs[0].location == "page:1"
        assert len(result.source_refs[0].content_hash) == 64
        candidates = get_candidates(job, db, "a", Response())
        assert [row["id"] for row in candidates["items"]] == result.question_version_ids
        assert db.scalar(select(func.count()).select_from(Grade)) == 0
        assert db.scalar(select(func.count()).select_from(QuestionVersion)) == 0
    assert provider.calls == 1


def test_reject_foreign_versions_jobs_and_stale_consent(study):
    provider = FakeProvider()
    with Session(study) as db:
        request = body(db)
        for changes in ({"material_version_ids": ["version-b"]}, {"course_id": "course-other"}):
            with pytest.raises(HTTPException, match="404"):
                queue_job(db, "a", request.model_copy(update=changes), provider, NOW)
        job = queue_job(db, "a", request, provider, NOW)
        with pytest.raises(HTTPException, match="404"):
            view(db, job, "b")
        with pytest.raises(HTTPException, match="404"):
            get_candidates(job, db, "b", Response())
        lease = claim(db, NOW)
        change_consent(db, "a", False, NOW)
        assert authorize_send(db, lease, provider, NOW) is None
        assert view(db, job).usage_status == "released"
        fresh = body(db, key="new", provider_name="different")
        with pytest.raises(HTTPException, match="403"):
            queue_job(db, "a", fresh, provider, NOW)
    assert provider.calls == 0


def test_deletion_after_send_prevents_publication_and_settles_known_charge(study):
    def delete_source():
        with Session(study) as db:
            remove("course-a", "material-a", db, "a")

    provider = FakeProvider(delete_source)
    with Session(study) as db:
        job = queue_job(db, "a", body(db), provider, NOW)
    assert process_one(study, provider, lambda: NOW)
    with Session(study) as db:
        result = view(db, job)
        assert (result.status, result.reason, result.usage_status) == ("cancelled", "sourcesUnavailable", "settled")
        assert result.available_sources == result.source_refs == []
        assert db.get(AiJob, job).result is None
        with pytest.raises(HTTPException, match="404"):
            get_candidates(job, db, "a", Response())


def test_blocked_inputs_and_partial_candidate_validation(study):
    class Mixed(FakeProvider):
        def generate(self, request, prepared):
            reply = super().generate(request, prepared)
            data = json.loads(reply.content)
            rows = data["candidates"]
            rows[0].pop("answer_or_points")
            rows[1]["source_refs"] = ["not-in-the-request"]
            rows[2]["knowledge_point_ids"] = ["unexpected"]
            rows.append(rows[4])
            return Reply(json.dumps(data), 120, 80)

    provider = Mixed()
    with Session(study) as db:
        assert view(db, queue_job(db, "a", body(db, key="disabled"), None, NOW)).reason == "providerUnavailable"
        job = queue_job(db, "a", body(db), provider, NOW)
    assert process_one(study, provider, lambda: NOW)
    with Session(study) as db:
        result = view(db, job)
        assert result.completion_kind == "partial"
        assert result.actual_composition == {"trueFalse": 1, "short": 1}
        document = db.get(MaterialVersion, "version-a")
        document.pages = {}
        document.outcome = {"processingStatus": "failed", "failedPages": [1, 2]}
        db.commit()
        blocked = queue_job(db, "a", body(db, key="empty"), provider, NOW)
        assert view(db, blocked).reason == "insufficientSources"
        assert view(db, blocked).usage_status == "released"


def test_concurrent_budget_accepts_at_most_one_reservation(study):
    provider = FakeProvider()
    provider.pricing = Pricing(1_000_000_000, 666_666_666)
    assert provider.pricing.cost(6000, 1500) == 7 * YUAN
    with Session(study) as db, db.begin():
        db.add(BudgetMonth(month=month_of(NOW), settled=78 * YUAN, reserved=15 * YUAN))

    def submit(user):
        with Session(study) as db:
            request = body(db, user)
            return view(db, queue_job(db, user, request, provider, NOW), user).status

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, ("a", "b"))) == ["blocked", "queued"]
    with Session(study) as db:
        budget = db.get(BudgetMonth, month_of(NOW))
        assert budget.reserved + budget.settled == 100 * YUAN


def test_unknown_outcome_retains_budget_and_cannot_resend(study):
    def timeout():
        raise OutcomeUnknown

    provider = FakeProvider(timeout)
    with Session(study) as db:
        request = body(db)
        job = queue_job(db, "a", request, provider, NOW)
    assert process_one(study, provider, lambda: NOW)
    assert not process_one(study, provider, lambda: NOW)
    with Session(study) as db:
        assert queue_job(db, "a", request, provider, NOW) == job
        row = db.get(AiJob, job)
        amount = row.reserved_amount
        assert (row.status, row.usage_status) == ("outcomeUnknown", "unknown")
        assert db.get(BudgetMonth, month_of(NOW)).reserved == amount
        reconcile(db, job, 70)
        budget = db.get(BudgetMonth, month_of(NOW))
        assert (budget.reserved, budget.settled) == (0, 70)
    assert provider.calls == 1


def test_worker_lease_recovery_before_and_after_send(study):
    provider = FakeProvider()
    later = NOW + LEASE_DURATION + timedelta(seconds=1)
    with Session(study) as db:
        first = queue_job(db, "a", body(db, key="before"), provider, NOW)
        old = claim(db, NOW)
        active = claim(db, later)
        assert old.job_id == active.job_id == first and active.version > old.version
        assert authorize_send(db, old, provider, later) is None
        invocation = authorize_send(db, active, provider, later)
        reply = provider.generate(invocation.request, invocation.prepared)
        assert record_reply(db, active, invocation, reply, provider, later)
    after_expiry = later + LEASE_DURATION + timedelta(seconds=1)
    assert process_one(study, provider, lambda: after_expiry)
    with Session(study) as db:
        publish(db, active, after_expiry)
        assert view(db, first).status == "succeeded"
        second = queue_job(db, "a", body(db, key="after"), provider, after_expiry)
        sending = claim(db, after_expiry)
        assert authorize_send(db, sending, provider, after_expiry)
        assert claim(db, after_expiry + LEASE_DURATION) is None
        row = db.get(AiJob, second)
        assert (row.status, row.reason, row.usage_status) == ("outcomeUnknown", "leaseExpiredAfterSend", "unknown")
    assert provider.calls == 1


def test_input_budget_and_beijing_daily_limit(study):
    provider = FakeProvider()
    with Session(study) as db:
        request = body(db, purpose="explanation")
        document = db.get(MaterialVersion, "version-a")
        document.pages = {"1": "二叉树" * 3_200}
        db.commit()
        prepared = prepare(request, load_sources(db, "a", request))
        assert prepared.truncated
        assert sum(len(message["content"].encode("utf-8")) for message in prepared.messages) + 256 <= INPUT_LIMIT
        for i in range(20):
            job = queue_job(db, "a", request.model_copy(update={"submission_id": f"explain-{i}"}), provider, NOW)
            lease = claim(db, NOW)
            assert lease.job_id == job
            assert authorize_send(db, lease, provider, NOW)
        blocked = queue_job(db, "a", request, provider, NOW)
        assert authorize_send(db, claim(db, NOW), provider, NOW) is None
        assert view(db, blocked).reason == "dailyExplanationLimit"
        next_day = NOW + timedelta(hours=2)
        job = queue_job(db, "a", request.model_copy(update={"submission_id": "new-day"}), provider, next_day)
        assert process_one(study, provider, lambda: next_day)
        assert view(db, job).status == "succeeded"
    assert provider.calls == 1


def test_deepseek_adapter_uses_only_bounded_source_context(study, monkeypatch):
    provider = DeepSeek("test-only", "mock-model", Pricing(YUAN, YUAN))
    calls = []

    def post(url, **kwargs):
        calls.append((url, kwargs["json"]))
        return type("Response", (), {"status_code": 200, "json": lambda self: {
            "id": "mock-completion", "usage": {"prompt_tokens": 200, "completion_tokens": 45},
            "choices": [{"message": {"content": '{"items":[]}'}, "finish_reason": "stop"}],
        }})()

    monkeypatch.setattr("app.ai.provider.httpx.post", post)
    with Session(study) as db:
        request = body(db, purpose="notes")
        result = provider.generate(request, prepare(request, load_sources(db, "a", request)))
    assert (result.input_tokens, result.output_tokens) == (200, 45)
    url, payload = calls[0]
    assert url == "https://api.deepseek.com/chat/completions"
    assert payload["response_format"] == {"type": "json_object"}
    assert payload["max_tokens"] == 1500
    assert payload["thinking"] == {"type": "disabled"}
    assert "tools" not in payload and "user" not in payload
    assert "binary tree" in payload["messages"][1]["content"]


def test_http_consent_job_and_private_candidates(study):
    provider = FakeProvider()
    with Session(study) as db, db.begin():
        token_a, token_b = (issue_session(db, user) for user in ("a", "b"))

    def use_test_database():
        with Session(study) as db:
            yield db

    app.dependency_overrides[database] = use_test_database
    app.dependency_overrides[get_provider] = lambda: provider
    try:
        with TestClient(app) as client:
            assert client.get("/api/ai/consents").status_code == 401
            client.cookies.set("session", token_a)
            response = client.post("/api/ai/consents", json={"accepted": True, "disclosureVersion": 2})
            assert response.status_code == 200, response.text
            consent = response.json()
            params = {"consentId": consent["consentId"], "expectedConsentVersion": consent["version"]}
            response = client.post("/api/ai/jobs", json={
                "courseId": "course-a", "materialVersionIds": ["version-a"],
                "purpose": "explanation", "submissionId": "http-1", **params,
            })
            assert response.status_code == 202, response.text
            path = response.headers["location"]
            assert process_one(study, provider)
            assert client.get(path).json()["status"] == "succeeded"
            assert client.get(f"{path}/candidates").json()["verificationStatus"] == "aiUnverified"
            client.cookies.set("session", token_b)
            assert client.get(path).status_code == 404
            assert client.get(f"{path}/candidates").status_code == 404
            client.cookies.set("session", token_a)
            assert client.delete("/api/ai/consents").status_code == 200
            assert client.get(f"{path}/candidates").status_code == 404
    finally:
        app.dependency_overrides.pop(database)
        app.dependency_overrides.pop(get_provider)

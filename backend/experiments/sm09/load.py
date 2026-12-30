"""Exercise 10 users and 1,000 attempts, and recover persisted jobs in a new process."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import timedelta
import math
import os
import platform
from subprocess import run
import sys
from threading import Event as ThreadEvent
from time import perf_counter, sleep

from fastapi import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.access import current_user
from app.ai.models import AiJob
from app.ai.provider import DemoProvider, LEASE_DURATION, get_provider, provider_identity
from app.ai.router import get_job
from app.ai.service import authorize_send, change_consent, claim, job_view, queue_job, read_job, record_reply
from app.ai.worker import process_one
from app.db import database
from app.models import Attempt, Event, Grade, Practice, PracticeItem, QuestionVersion, User
from app.practice.preview import preview
from app.practice.records import week
from app.seed import issue_session

from .lab import BACKEND, OWNER, add_document, evidence, fixtures, job_input, laboratory, now, provider

USERS = 10
ATTEMPTS_PER_USER = 100
BASIC_LIMIT_MS = 2000
EXPLANATION_LIMIT_MS = 10000


def seed_load(engine, material, adapter):
    users, when = [], now()
    with Session(engine) as db:
        for index in range(USERS):
            user = f"sm09-load-{index}"
            db.add(User(id=user))
            db.flush()
            add_document(db, user, user, material)
            db.flush()
            db.add_all([
                Practice(id=user, user_id=user, course_id=user),
                QuestionVersion(id=user, course_id=user, knowledge_point="栈", kind="single",
                                verification="verified", answer="B",
                                prompt={"stem": "A、B 依次入栈时谁先出？", "topic": "栈", "options": ["A", "B"]}),
            ])
            db.flush()
            db.add(PracticeItem(practice_id=user, question_id=user))
            rows = [f"{user}-attempt-{number}" for number in range(ATTEMPTS_PER_USER)]
            db.add_all([Attempt(id=attempt, practice_id=user, question_id=user, answer="B",
                                skipped=False, created_at=when) for attempt in rows])
            db.flush()
            db.add_all([Grade(attempt_id=attempt, revision=1, category="verified", score=1, maximum=1)
                        for attempt in rows])
            db.add_all([Event(user_id=user, course_id=user, kind="attemptGraded", occurred_at=when,
                              payload={"attemptId": attempt, "revision": 1}) for attempt in rows])
            token = issue_session(db, user)
            db.commit()
            consent = change_consent(db, user, True, when, provider_name=adapter.name)
            case = {"id": "load-explanation", "materials": [user], "terms": ["栈"]}
            users.append((user, token, job_input(case, consent.consent_id, consent.version)))
        total = db.scalar(select(func.count()).select_from(Attempt))
    return users, total


def sample_summary(samples, limit):
    ordered = sorted(samples)
    percentile = ordered[math.ceil(len(ordered) * 0.95) - 1]
    return {"count": len(ordered), "p95Ms": round(percentile, 2), "targetMs": limit,
            "overTarget": sum(value > limit for value in ordered), "targetMet": percentile <= limit}


@contextmanager
def client_factory(engine, adapter, transport):
    if transport == "service":
        @contextmanager
        def service_client(token):
            # Use the real cookie resolver and endpoint handlers with a fresh session for each request.
            def request(operation, value):
                with Session(engine) as db:
                    user = current_user(db, token)
                    if operation == "week":
                        return week(value, db, user)
                    if operation == "preview":
                        return preview(value, db, user)
                    if operation == "create":
                        # Keep the service transport on the same queue and read path as
                        # the HTTP endpoint without constructing a partially bound Request.
                        job_id = queue_job(db, user, value, adapter, now())
                        return job_view(db, read_job(db, user, job_id)).model_dump(by_alias=True)
                    return get_job(value, db, user, Response()).model_dump(by_alias=True)
            yield request
        yield service_client
        return

    from fastapi.testclient import TestClient
    from app.main import app

    def test_database():
        with Session(engine) as db:
            yield db

    @contextmanager
    def asgi_client(token):
        with TestClient(app, cookies={"session": token}) as client:
            def request(operation, value):
                if operation == "create":
                    response = client.post("/api/ai/jobs", json=value.model_dump(mode="json", by_alias=True))
                elif operation == "status":
                    response = client.get(f"/api/ai/jobs/{value}")
                else:
                    response = client.get(f"/api/practice/{operation}", params={"courseId": value})
                response.raise_for_status()
                return response.json()
            yield request

    original = app.dependency_overrides.copy()
    app.dependency_overrides.update({database: test_database, get_provider: lambda: adapter})
    try:
        yield asgi_client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original)


def measure(engine, adapter, transport, users, rounds):
    stop_worker = ThreadEvent()

    def worker():
        while not stop_worker.is_set():
            if not process_one(engine, adapter):
                stop_worker.wait(0.02)

    def student(opener, profile):
        course, token, body = profile
        events = {"week": [], "preview": [], "explanation": []}
        with opener(token) as request:
            started = perf_counter()
            job = request("create", body)
            waiting = {"queued", "running", "validating"}
            finished = None if job["status"] in waiting else perf_counter()
            for _ in range(rounds):
                for operation in ("week", "preview"):
                    initial = perf_counter()
                    current = request(operation, course)
                    events[operation].append((perf_counter() - initial) * 1000)
                    if operation == "week" and current["verified"]["correct"] != ATTEMPTS_PER_USER:
                        raise RuntimeError("Seeded weekly attempt count is incorrect")
                if finished is None:
                    job = request("status", job["jobId"])
                    if job["status"] not in waiting:
                        finished = perf_counter()
            deadline = started + 30
            while finished is None and perf_counter() < deadline:
                sleep(0.03)
                job = request("status", job["jobId"])
                if job["status"] not in waiting:
                    finished = perf_counter()
            events["explanation"].append(((finished or perf_counter()) - started) * 1000)
            return events, {"jobId": job["jobId"], "status": job["status"], "reason": job["reason"]}

    with client_factory(engine, adapter, transport) as opener, ThreadPoolExecutor(max_workers=USERS + 1) as pool:
        worker_result = pool.submit(worker)
        try:
            pending = [pool.submit(student, opener, user) for user in users]
            results = [job.result() for job in pending]
        finally:
            stop_worker.set()
            worker_result.result()
    # Measure explanation separately through its terminal job status, with queue/poll time included.
    records, explain_jobs = zip(*results, strict=True)
    latency = {key: sample_summary([value for row in records for value in row[key]], limit)
               for key, limit in (("week", BASIC_LIMIT_MS), ("preview", BASIC_LIMIT_MS),
                                  ("explanation", EXPLANATION_LIMIT_MS))}
    return latency, explain_jobs


def restart_recovery(data):
    demo = DemoProvider()
    with laboratory(data) as engine:
        past = now() - 2 * LEASE_DURATION
        with Session(engine) as db:
            consent = change_consent(db, OWNER, True, past, provider_name=demo.name)
            for key in ("persisted-reply", "send-intent"):
                case = {"id": key, "materials": ["math-v1"], "terms": ["导数"], "purpose": "notes"}
                request = job_input(case, consent.consent_id, consent.version)
                job_id = queue_job(db, OWNER, request, demo, past)
                lease = claim(db, past)
                invocation = authorize_send(db, lease, demo, past)
                if key == "persisted-reply":
                    persisted = job_id
                    reply = demo.generate(invocation.request, invocation.prepared)
                    if not record_reply(db, lease, invocation, reply, demo, past):
                        raise RuntimeError("Failed to stage a validated model reply")
                else:
                    uncertain = job_id
        env = {**os.environ, "DATABASE_URL": engine.url.render_as_string(), "STUDYMATE_AI_PROVIDER": "demo"}
        for _ in range(2):
            run([sys.executable, "-m", "app.ai.worker", "--once"], cwd=BACKEND, env=env, check=True, timeout=30)
        with Session(engine) as db:
            saved, missing = db.get(AiJob, persisted), db.get(AiJob, uncertain)
            recovered = saved.status == "succeeded" and len(saved.result["items"]) == 1
            reserved = missing.status == "outcomeUnknown" and missing.usage_status == "unknown" and missing.result is None
            return {"separateWorkerProcess": True, "persistedReply": saved.status,
                    "sendIntentWithoutReply": missing.status, "unknownReservationRetained": reserved,
                    "passed": recovered and reserved}


def load(mode, transport, rounds, *, adapter=None):
    if rounds < 1:
        raise ValueError("--rounds must be positive")
    data = fixtures()
    adapter = adapter or provider(mode)
    with laboratory(data) as engine:
        users, total = seed_load(engine, data["materials"]["structures-v1"], adapter)
        latency, explain_jobs = measure(engine, adapter, transport, users, rounds)
    recovery = restart_recovery(data)
    completed = sum(job["status"] == "succeeded" for job in explain_jobs)
    decision = "partial" if transport != "asgi" or mode != "deepseek" else (
        "passed" if all(row["targetMet"] for row in latency.values()) and completed == USERS and recovery["passed"]
        else "failed")
    return {**evidence("load", data), "environment": {"os": platform.platform(), "database": "temporary SQLite",
                                                       "transport": transport},
            "provider": provider_identity(adapter), "concurrentUsers": len(users), "seededAttempts": total,
            "requestsPerUserPerOrdinaryEndpoint": rounds, "latency": latency,
            "explanationCompleted": completed, "explanationJobs": explain_jobs,
            "workerRecovery": recovery, "decision": decision}

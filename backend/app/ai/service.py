from contextlib import contextmanager
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from ..auth.access import accessible_course
from ..models import Account, User
from .budget import close_reservation, day_bounds, month_of, reserve
from .candidates import validate_reply
from .models import AiConsent, AiJob, ConsentResult, DISCLOSURE_VERSION, JobInput, JobResult
from .provider import (
    DAILY_EXPLANATIONS, INPUT_LIMIT, LEASE_DURATION, OUTPUT_LIMIT, Prepared, Provider, Reply,
    prepare, provider_identity,
)
from .sources import SourceUnavailable, Sources, digest_json, load_sources

BUDGET_WARNING = "本月 AI 预算已达到提醒线"
DEMO_WARNING = "本地演示结果，未调用外部模型"


@contextmanager
def write(db: Session):
    if db.get_bind().dialect.name == "sqlite":
        # SQLite has no row locks. Serialize writers across independent connections.
        connection = db.connection()
        if not connection.connection.driver_connection.in_transaction:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def utc(value: datetime) -> datetime:
    return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)


def valid_consent(db: Session, user: str, request: JobInput, *, provider_name: str | None = None,
                  lock: bool = False) -> bool:
    consent = db.get(AiConsent, request.consent_id, populate_existing=True, with_for_update=lock)
    return (consent is not None and consent.user_id == user and consent.revoked_at is None
            and consent.version == request.expected_consent_version
            and consent.disclosure_version == DISCLOSURE_VERSION
            and (provider_name is None or consent.provider_name == provider_name))


def change_consent(db: Session, user: str, active: bool, now: datetime,
                   *, provider_name: str = "unavailable") -> ConsentResult:
    with write(db):
        db.get(User, user, with_for_update=True)
        consent = db.scalar(select(AiConsent).where(AiConsent.user_id == user).with_for_update())
        if consent is None:
            if not active:
                raise HTTPException(404, "AI consent not found")
            consent = AiConsent(id=uuid4().hex, user_id=user, version=1,
                                disclosure_version=DISCLOSURE_VERSION, granted_at=now, provider_name=provider_name)
            db.add(consent)
        elif active and (consent.revoked_at is not None or consent.disclosure_version != DISCLOSURE_VERSION
                         or consent.provider_name != provider_name):
            consent.version += 1
            consent.granted_at = now
            consent.disclosure_version = DISCLOSURE_VERSION
            consent.revoked_at = None
            consent.provider_name = provider_name
        elif not active and consent.revoked_at is None:
            consent.version += 1
            consent.revoked_at = now
            unsent = db.scalars(select(AiJob).where(
                AiJob.user_id == user, AiJob.sent_at.is_(None),
                AiJob.status.in_(("queued", "running")),
            ).with_for_update())
            for job in unsent:
                stop_unsent(db, job, "consentRevoked", status="cancelled")
        return ConsentResult(consent_id=consent.id, version=consent.version,
                             active=consent.revoked_at is None)


def stop_unsent(db: Session, job: AiJob, reason: str, *, status: str = "blocked"):
    close_reservation(db, job)
    job.status, job.reason, job.leased_until = status, reason, None


def trial_access(db, user, provider):
    name = os.getenv("STUDYMATE_AI_TRIAL_USERNAME")
    if not provider or provider.name != "DeepSeek" or name is None:
        return "open"
    account = db.get(Account, user)
    if name.strip() and account and account.username == name.strip().lower():
        return "invited"
    return "inviteOnly"


def trial_allowed(db, user, provider):
    return trial_access(db, user, provider) != "inviteOnly"


def queue_job(db: Session, user: str, request: JobInput, provider: Provider | None, now: datetime) -> str:
    payload = request.model_dump(mode="json", exclude={"question"} if request.question is None else set())
    request_hash = digest_json(payload)
    with write(db):
        db.get(User, user, with_for_update=True)
        accessible_course(db, user, request.course_id)
        if not trial_allowed(db, user, provider):
            raise HTTPException(403, "AI 功能正在限定账号试用。")
        existing = db.scalar(select(AiJob).where(AiJob.user_id == user, AiJob.purpose == request.purpose,
                                                  AiJob.submission_id == request.submission_id))
        if existing:
            if request_hash != existing.request_hash:
                raise HTTPException(409, "AI submission ID already used with different input")
            return existing.id
        if not valid_consent(db, user, request, provider_name=provider.name if provider else None, lock=True):
            raise HTTPException(403, "Current AI consent required")
        try:
            sources = load_sources(db, user, request, lock=True)
        except SourceUnavailable as exc:
            raise HTTPException(404, "AI material version not available") from exc

        job = AiJob(id=uuid4().hex, user_id=user, course_id=request.course_id, purpose=request.purpose,
                    submission_id=request.submission_id, request_hash=request_hash, request=payload,
                    source_digest=sources.digest, created_at=now, status="blocked", usage_status="released",
                    warnings=list(sources.warnings), failed_pages=list(sources.failed_pages))
        db.add(job)
        if provider is None:
            job.reason = "providerUnavailable"
        elif not sources.fragments:
            job.reason = "insufficientSources"
        elif not prepare(request, sources).fragments:
            job.reason = "inputLimit"
        else:
            job.provider = provider_identity(provider)
            amount = provider.pricing.cost(INPUT_LIMIT, OUTPUT_LIMIT)
            month = month_of(now)
            allowed, warn = reserve(db, month, amount)
            if allowed:
                job.status, job.usage_status = "queued", "reserved"
                job.budget_month, job.reserved_amount = month, amount
                if warn:
                    job.warnings = [*job.warnings, BUDGET_WARNING]
                if provider.name == "localDemo":
                    job.warnings = [*job.warnings, DEMO_WARNING]
            else:
                job.reason = "budgetLimit"
        return job.id


def read_job(db: Session, user: str, job_id: str) -> AiJob:
    job = db.get(AiJob, job_id)
    if job is None or job.user_id != user:
        raise HTTPException(404, "AI job not found")
    accessible_course(db, user, job.course_id)
    return job


def current_sources(db: Session, job: AiJob, *, lock: bool = False) -> tuple[Sources | None, str | None]:
    request = JobInput.model_validate(job.request)
    if not valid_consent(db, job.user_id, request,
                         provider_name=job.provider["name"] if job.provider else None, lock=lock):
        return None, "consentRevoked"
    try:
        sources = load_sources(db, job.user_id, request, lock=lock)
    except SourceUnavailable:
        return None, "sourcesUnavailable"
    if job.source_digest != sources.digest:
        return None, "sourcesChanged"
    return sources, None


def job_view(db: Session, job: AiJob) -> JobResult:
    sources, restriction = current_sources(db, job)
    if restriction:
        status = "outcomeUnknown" if job.status == "outcomeUnknown" else "cancelled"
        return JobResult(job_id=job.id, status=status, reason=restriction, usage_status=job.usage_status)
    result = job.result if job.status == "succeeded" else None
    warnings = job.warnings
    if result:
        warnings = [*warnings, *result.get("warnings", [])]
    fields = {} if not result else {key: result[key] for key in
                                    ("completionKind", "questionVersionIds", "actualComposition", "sourceRefs")}
    available = [] if sources is None else [fragment.ref for fragment in sources.fragments]
    return JobResult(job_id=job.id, status=job.status, reason=job.reason, usage_status=job.usage_status,
                     warnings=warnings, failed_pages=job.failed_pages, available_sources=available, **fields)


@dataclass(frozen=True)
class Lease:
    job_id: str
    user_id: str
    version: int
    validating: bool


def claim(db: Session, now: datetime) -> Lease | None:
    with write(db):
        while True:
            job = db.scalar(
                select(AiJob).where(or_(AiJob.status == "queued",
                                       and_(AiJob.status.in_(("running", "validating")), AiJob.leased_until <= now)))
                .order_by(AiJob.created_at, AiJob.id).limit(1).with_for_update(skip_locked=True)
            )
            if job is None:
                return None
            if job.status == "running" and job.sent_at is not None:
                mark_unknown(job, "leaseExpiredAfterSend")
                db.flush()
                continue
            job.lease_version += 1
            job.leased_until = now + LEASE_DURATION
            validating = job.status == "validating"
            if not validating:
                job.status = "running"
            return Lease(job.id, job.user_id, job.lease_version, validating)


def locked_job(db: Session, lease: Lease, now: datetime, status: str) -> AiJob | None:
    job = db.get(AiJob, lease.job_id, populate_existing=True, with_for_update=True)
    if (job is None or job.lease_version != lease.version or job.status != status
            or not job.leased_until or utc(job.leased_until) <= now):
        return None
    return job


@dataclass(frozen=True)
class Invocation:
    id: str
    request: JobInput
    prepared: Prepared
    started_at: datetime


def authorize_send(db: Session, lease: Lease, provider: Provider | None, now: datetime) -> Invocation | None:
    with write(db):
        db.get(User, lease.user_id, with_for_update=True)
        job = locked_job(db, lease, now, "running")
        if job is None or job.sent_at is not None:
            return None
        sources, restriction = current_sources(db, job, lock=True)
        if restriction:
            stop_unsent(db, job, restriction, status="cancelled")
            return None
        if provider is None or job.provider != provider_identity(provider) or not trial_allowed(db, lease.user_id, provider):
            stop_unsent(db, job, "providerUnavailable")
            return None

        request = JobInput.model_validate(job.request)
        prepared = prepare(request, sources)
        if not prepared.fragments:
            stop_unsent(db, job, "inputLimit")
            return None
        if job.purpose == "explanation":
            start, end = day_bounds(now)
            count = db.scalar(select(func.count()).select_from(AiJob).where(
                AiJob.user_id == job.user_id, AiJob.purpose == "explanation",
                AiJob.sent_at >= utc(start), AiJob.sent_at < utc(end),
            ))
            if count >= DAILY_EXPLANATIONS:
                stop_unsent(db, job, "dailyExplanationLimit")
                return None

        month = month_of(now)
        if month != job.budget_month:
            close_reservation(db, job)
            allowed, warn = reserve(db, month, job.reserved_amount)
            if not allowed:
                stop_unsent(db, job, "budgetLimit")
                return None
            job.budget_month, job.usage_status = month, "reserved"
            if warn and BUDGET_WARNING not in job.warnings:
                job.warnings = [*job.warnings, BUDGET_WARNING]

        job.sent_at = now
        job.invocation_id = uuid4().hex
        job.leased_until = now + LEASE_DURATION
        return Invocation(job.invocation_id, request, prepared, now)


def mark_unknown(job: AiJob, reason: str):
    job.status, job.reason, job.leased_until = "outcomeUnknown", reason, None
    job.usage_status = "unknown"


def record_failure(db: Session, lease: Lease, now: datetime, *, rejected: bool):
    with write(db):
        job = locked_job(db, lease, now, "running")
        if job is None or job.sent_at is None:
            return
        if rejected:
            close_reservation(db, job)
            job.status, job.reason, job.leased_until = "failed", "providerRejected", None
        else:
            mark_unknown(job, "providerOutcomeUnknown")


def record_reply(db: Session, lease: Lease, invocation: Invocation, reply: Reply,
                 provider: Provider, now: datetime) -> bool:
    result, reason = validate_reply(invocation.request, invocation.prepared, reply, invocation.id)
    with write(db):
        job = locked_job(db, lease, now, "running")
        if job is None or job.invocation_id != invocation.id:
            return False
        charge = provider.pricing.cost(reply.input_tokens, reply.output_tokens)
        close_reservation(db, job, charge)
        job.usage = {"promptTokens": reply.input_tokens, "completionTokens": reply.output_tokens,
                     "providerId": reply.provider_id, "chargedMicros": charge,
                     "elapsedMs": max(0, round((now - invocation.started_at).total_seconds() * 1000))}
        if result is None:
            job.status, job.reason, job.leased_until = "failed", reason, None
            return False
        if invocation.prepared.truncated:
            result["warnings"] = ["部分资料因输入上限未发送"]
        job.result, job.status = result, "validating"
        return True


def publish(db: Session, lease: Lease, now: datetime):
    with write(db):
        db.get(User, lease.user_id, with_for_update=True)
        job = locked_job(db, lease, now, "validating")
        if job is None:
            return
        _, restriction = current_sources(db, job, lock=True)
        job.status = "cancelled" if restriction else "succeeded"
        job.reason, job.leased_until = restriction, None
        if restriction:
            job.result = None


def reconcile(db: Session, job_id: str, charge: int):
    """Record independently verified billing, without invoking the provider again."""
    with write(db):
        job = db.get(AiJob, job_id, with_for_update=True)
        if job is None or job.status != "outcomeUnknown" or job.usage_status != "unknown":
            raise ValueError("Job has no outstanding unknown charge")
        close_reservation(db, job, charge)
        job.usage = {"chargedMicros": charge, "reconciled": True}

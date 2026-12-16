from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select

from ..access import CurrentUser, DB
from .models import AiConsent, CandidateResult, ConsentInput, ConsentResult, DISCLOSURE_VERSION, JobInput, JobResult
from .provider import Provider, get_provider
from .service import change_consent, job_view, queue_job, read_job

router = APIRouter(prefix="/api/ai", tags=["ai"])
ConfiguredProvider = Annotated[Provider | None, Depends(get_provider)]


@router.get("/consents/disclosure")
def disclosure(provider: ConfiguredProvider):
    name = provider.name if provider else "unavailable"
    return {"disclosureVersion": DISCLOSURE_VERSION,
            "provider": name,
            "scope": ("将所选课程资料的必要文字片段与本次任务范围发送给 DeepSeek。可随时撤回同意。"
                      if name == "DeepSeek" else "本地演示处理课程资料片段。可随时撤回同意。")}


@router.get("/consents", response_model=ConsentResult)
def consent_status(db: DB, user: CurrentUser, provider: ConfiguredProvider, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    row = db.scalar(select(AiConsent).where(AiConsent.user_id == user))
    if row is None:
        raise HTTPException(404, "AI consent not found")
    name = provider.name if provider else "unavailable"
    return ConsentResult(consent_id=row.id, version=row.version,
                         active=row.revoked_at is None and row.disclosure_version == DISCLOSURE_VERSION
                         and row.provider_name == name)


@router.post("/consents", response_model=ConsentResult)
def grant_consent(body: ConsentInput, db: DB, user: CurrentUser, provider: ConfiguredProvider):
    return change_consent(db, user, body.accepted, datetime.now(timezone.utc),
                          provider_name=provider.name if provider else "unavailable")


@router.delete("/consents", response_model=ConsentResult)
def revoke_consent(db: DB, user: CurrentUser):
    return change_consent(db, user, False, datetime.now(timezone.utc))


@router.post("/jobs", response_model=JobResult, status_code=202)
def create_job(body: JobInput, db: DB, user: CurrentUser, provider: ConfiguredProvider, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    job_id = queue_job(db, user, body, provider, datetime.now(timezone.utc))
    response.headers["Location"] = f"/api/ai/jobs/{job_id}"
    return job_view(db, read_job(db, user, job_id))


@router.get("/jobs/{job_id}", response_model=JobResult)
def get_job(job_id: str, db: DB, user: CurrentUser, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    return job_view(db, read_job(db, user, job_id))


@router.get("/jobs/{job_id}/candidates", response_model=CandidateResult)
def get_candidates(job_id: str, db: DB, user: CurrentUser, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    job = read_job(db, user, job_id)
    if job_view(db, job).status != "succeeded":
        raise HTTPException(404, "AI candidates not available")
    return {"jobId": job.id, "purpose": job.purpose, "verificationStatus": "aiUnverified",
            "items": job.result["items"]}

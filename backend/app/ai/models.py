from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from pydantic.alias_generators import to_camel
from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import mapped_column

from ..db import Base

Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]
Purpose = Literal["questionGeneration", "explanation", "notes", "comment"]
QuestionType = Literal["single", "multiple", "fill", "true_false", "short"]
Status = Literal["queued", "running", "validating", "succeeded", "failed", "blocked", "outcomeUnknown", "cancelled"]
UsageStatus = Literal["reserved", "settled", "unknown", "released"]
TYPE_NAMES = {"single": "single", "multiple": "multiple", "fill": "fill",
              "true_false": "trueFalse", "short": "short"}
DISCLOSURE_VERSION = 2


class Schema(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class ConsentInput(Schema):
    accepted: Literal[True]
    disclosure_version: Literal[2]


class ConsentResult(Schema):
    consent_id: str
    version: int
    active: bool


class TypeCounts(Schema):
    single: int = Field(0, ge=0, le=30)
    multiple: int = Field(0, ge=0, le=30)
    fill: int = Field(0, ge=0, le=30)
    true_false: int = Field(0, ge=0, le=30)
    short: int = Field(0, ge=0, le=30)


class JobInput(Schema):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=800)] | None = None
    course_id: Identifier
    purpose: Purpose
    material_version_ids: list[Identifier] = Field(min_length=1, max_length=20)
    knowledge_point_ids: list[Identifier] = Field(default_factory=list, max_length=30)
    consent_id: Identifier
    expected_consent_version: int = Field(ge=1)
    submission_id: Identifier
    question_count: int | None = Field(None, ge=1, le=30)
    type_counts: TypeCounts | None = None

    @model_validator(mode="after")
    def validate_request(self):
        if self.question and (self.purpose not in ("questionGeneration", "explanation")
                              or "\x00" in self.question):
            raise ValueError("Invalid question")
        if len(set(self.material_version_ids)) != len(self.material_version_ids):
            raise ValueError("materialVersionIds must be unique")
        if len(set(self.knowledge_point_ids)) != len(self.knowledge_point_ids):
            raise ValueError("knowledgePointIds must be unique")
        if self.purpose != "questionGeneration":
            if self.question_count is not None or self.type_counts is not None:
                raise ValueError("Question settings apply to questionGeneration")
        elif self.type_counts is not None:
            total = sum(self.type_counts.model_dump().values())
            if not 1 <= total <= 30 or (self.question_count is not None and total != self.question_count):
                raise ValueError("typeCounts must match questionCount")
        return self

    def composition(self) -> dict[str, int]:
        if self.type_counts is not None:
            return self.type_counts.model_dump()
        count = self.question_count or 15
        if count == 15:
            return {"single": 4, "multiple": 3, "fill": 3, "true_false": 3, "short": 2}
        return {"single": count}


class SourceRef(Schema):
    fragment_id: str
    material_version_id: str
    location: str
    content_hash: str


class JobResult(Schema):
    job_id: str
    status: Status
    completion_kind: Literal["complete", "partial"] | None = None
    reason: str | None = None
    question_version_ids: list[str] = Field(default_factory=list)
    verification_status: Literal["aiUnverified"] = "aiUnverified"
    actual_composition: dict[str, int] = Field(default_factory=dict)
    usage_status: UsageStatus
    source_refs: list[SourceRef] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    failed_pages: list[int | str] = Field(default_factory=list)
    available_sources: list[SourceRef] = Field(default_factory=list)


class QuestionCandidate(Schema):
    review_topic: str | None = None
    id: str
    type: Literal["single", "multiple", "fill", "trueFalse", "short"]
    stem: str
    options: list[str]
    answer_or_points: str | list[str] | bool
    knowledge_point_ids: list[str]
    source_refs: list[SourceRef]


class TextCandidate(Schema):
    id: str
    text: str
    source_refs: list[SourceRef]


class CandidateResult(Schema):
    job_id: str
    purpose: Purpose
    verification_status: Literal["aiUnverified"]
    items: list[QuestionCandidate | TextCandidate]


class AiConsent(Base):
    __tablename__ = "ai_consents"
    id = mapped_column(String(64), primary_key=True)
    user_id = mapped_column(ForeignKey("users.id"), nullable=False, unique=True)
    version = mapped_column(Integer, nullable=False)
    disclosure_version = mapped_column(Integer, nullable=False)
    provider_name = mapped_column(String(24), nullable=False)
    granted_at = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at = mapped_column(DateTime(timezone=True))


class BudgetMonth(Base):
    __tablename__ = "ai_budget_months"
    month = mapped_column(String(7), primary_key=True)
    reserved = mapped_column(BigInteger, nullable=False, default=0)
    settled = mapped_column(BigInteger, nullable=False, default=0)


class AiJob(Base):
    __tablename__ = "ai_jobs"
    __table_args__ = (
        UniqueConstraint("user_id", "purpose", "submission_id", name="uq_ai_job_submission"),
        Index("ix_ai_jobs_claim", "status", "leased_until", "created_at"),
        Index("ix_ai_jobs_explanations", "user_id", "purpose", "sent_at"),
    )

    id = mapped_column(String(64), primary_key=True)
    user_id = mapped_column(ForeignKey("users.id"), nullable=False)
    course_id = mapped_column(ForeignKey("courses.id"), nullable=False)
    purpose = mapped_column(String(24), nullable=False)
    submission_id = mapped_column(String(128), nullable=False)
    request_hash = mapped_column(String(64), nullable=False)
    request = mapped_column(JSON, nullable=False)
    source_digest = mapped_column(String(64))
    status = mapped_column(String(24), nullable=False)
    reason = mapped_column(String(64))
    result = mapped_column(JSON)
    warnings = mapped_column(JSON, nullable=False, default=list)
    failed_pages = mapped_column(JSON, nullable=False, default=list)
    provider = mapped_column(JSON)
    usage = mapped_column(JSON)
    usage_status = mapped_column(String(16), nullable=False)
    budget_month = mapped_column(ForeignKey("ai_budget_months.month"))
    reserved_amount = mapped_column(BigInteger, nullable=False, default=0)
    created_at = mapped_column(DateTime(timezone=True), nullable=False)
    sent_at = mapped_column(DateTime(timezone=True))
    invocation_id = mapped_column(String(64), unique=True)
    lease_version = mapped_column(Integer, nullable=False, default=0)
    leased_until = mapped_column(DateTime(timezone=True))


class StudyMark(Base):
    """A private reference only. Never copy answers into the shared course bank."""
    __tablename__ = "ai_study_marks"
    job_id = mapped_column(ForeignKey("ai_jobs.id"), primary_key=True)
    item_id = mapped_column(String(64), primary_key=True)
    feedback = mapped_column(String(16))
    saved_at = mapped_column(DateTime(timezone=True))

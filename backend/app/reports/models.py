from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel
from sqlalchemy import Date, ForeignKey, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import mapped_column

from ..db import Base


class SnapshotRow(Base):
    __tablename__ = "weekly_report_snapshots"
    __table_args__ = (
        UniqueConstraint("user_id", "course_id", "week_start", "version"),
    )

    id = mapped_column(String(32), primary_key=True)
    user_id = mapped_column(ForeignKey("users.id"), nullable=False)
    course_id = mapped_column(ForeignKey("courses.id"), nullable=False)
    week_start = mapped_column(Date, nullable=False)
    version = mapped_column(Integer, nullable=False)
    payload = mapped_column(JSON, nullable=False)


class ReportModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class AttemptRecord(ReportModel):
    attempt_id: str
    question_version_id: str
    topic: str
    submitted_at: datetime
    revision: int
    redo_of: str | None
    category: Literal["verified", "reference", "selfAssessment", "skipped"]
    score: float | None
    maximum: float | None
    answer_seen: bool = False


class ReviewRecord(ReportModel):
    task_id: str
    topic: str
    original_due: date
    due: date
    status: Literal["pending", "postponed", "ignored", "completed"]
    completed_by_week_end: bool


class Scores(ReportModel):
    count: int
    earned: float
    possible: float
    correct: int
    percent: float | None


class Sample(ReportModel):
    count: int
    distinct_questions: int
    correct: int
    percent: float | None


class TopicPerformance(ReportModel):
    topic: str
    sample: Sample


class Trend(ReportModel):
    current: Sample
    previous: Sample
    change_points: float | None


class ReviewProgress(ReportModel):
    completed: int
    due: int
    percent: float | None


class Adjustment(ReportModel):
    kind: Literal["review", "weak"]
    topic: str
    reason: Literal["review_due", "verified_below_60"]
    task_id: str | None = None
    original_due: date | None = None


class WeeklyMetrics(ReportModel):
    verified: Scores
    reference: Scores
    self_assessments: int
    skipped: int
    redone: int
    review: ReviewProgress
    recent_performance: list[TopicPerformance]
    trend: Trend
    attempts: list[AttemptRecord]
    reviews: list[ReviewRecord]
    adjustments: list[Adjustment]


class WeeklySnapshot(WeeklyMetrics):
    aggregate_id: str
    course_id: str
    week_start: date
    week_end: date
    data_cutoff: datetime
    data_revision: int
    rule_version: str
    version: int
    supersedes_aggregate_id: str | None


class ScheduledAdjustment(Adjustment):
    minutes: int


class PlanSuggestion(ReportModel):
    aggregate_id: str
    course_id: str
    week_start: date
    data_revision: int
    rule_version: str
    limit_minutes: int
    adjustments: list[ScheduledAdjustment]
    uncovered: list[Adjustment]

"""SM-04 计划确认模块的数据模型。

字段命名遵循 docs/contracts/interfaces.md：外部接口使用 camelCase，Python 侧使用 snake_case。
所有时间按北京时间（Asia/Shanghai）解释，本周窗口为周一至周日。
"""

from __future__ import annotations

import re
from datetime import date, datetime, timezone
from typing import Annotated, Literal

from pydantic import BeforeValidator, BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic.alias_generators import to_camel

TIME_PATTERN = r"^([01]\d|2[0-3]):([0-5]\d)$"
_TIME_RE = re.compile(TIME_PATTERN)

# BR-15：每周 0.5–168 小时，考核日期在未来一年内。
MIN_WEEKLY_HOURS = 0.5
MAX_WEEKLY_MINUTES = 7 * 24 * 60
MAX_WEEKLY_HOURS = MAX_WEEKLY_MINUTES / 60
HORIZON_DAYS = 365

# BR-15：预留 20% 时间处理错题。
BUFFER_RATIO = 0.20
# 排程最小粒度，与界面 15 分钟时段一致。
SLOT_STEP_MINUTES = 15


def to_minutes(value: str) -> int:
    """把 ``HH:MM`` 转成当日分钟数。"""

    if value == "24:00":
        return 1440
    match = _TIME_RE.match(value)
    if match is None:  # pragma: no cover - 由 pydantic 先拦截
        raise ValueError(f"时间格式应为 HH:MM：{value}")
    return int(match.group(1)) * 60 + int(match.group(2))


def to_hhmm(minutes: int) -> str:
    """把当日分钟数转回 ``HH:MM``。"""

    return f"{minutes // 60:02d}:{minutes % 60:02d}"


class BaseSchema(BaseModel):
    """统一启用 camelCase 别名，出参同样按别名序列化。"""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class AvailabilityWindow(BaseSchema):
    """一段可用时段。``weekday`` 0 表示周一。"""

    weekday: int = Field(ge=0, le=6, description="0=周一 … 6=周日")
    start: str = Field(pattern=TIME_PATTERN, description="开始时间 HH:MM")
    end: str = Field(pattern=r"^(([01]\d|2[0-3]):[0-5]\d|24:00)$", description="结束时间 HH:MM")

    @model_validator(mode="after")
    def _check_order(self) -> AvailabilityWindow:
        if to_minutes(self.start) >= to_minutes(self.end):
            raise ValueError("可用时段的结束时间必须晚于开始时间")
        return self


class PlanGoal(BaseSchema):
    """BR-15 的目标输入。"""

    practice_minutes: int | None = Field(default=None, ge=15, le=180)
    exam_date: date = Field(description="考核日期，须在未来一年内")
    scope: Annotated[list[str], Field(min_length=1, description="学习范围")]
    weekly_budget_minutes: int | None = Field(default=None, ge=30, le=MAX_WEEKLY_MINUTES, strict=True)
    weekly_budget_hours: float | None = Field(
        default=None, exclude=True, ge=MIN_WEEKLY_HOURS, le=MAX_WEEKLY_HOURS, description="每周学习预算（小时）"
    )
    availability: list[AvailabilityWindow] = Field(default_factory=list)

    @model_validator(mode="after")
    def budget(self):
        if self.weekly_budget_hours is not None:
            minutes = self.weekly_budget_hours * 60
            if abs(minutes - round(minutes)) > 1e-7 or self.weekly_budget_minutes not in (None, round(minutes)):
                raise ValueError("时间需精确到整分钟，小时和分钟预算须一致")
            self.weekly_budget_minutes = round(minutes)
        return self

    @property
    def capacity_minutes(self) -> int:
        if self.weekly_budget_minutes is not None:
            return self.weekly_budget_minutes
        return sum(to_minutes(w.end) - to_minutes(w.start) for w in self.availability)

    @field_validator("scope")
    @classmethod
    def _strip_scope(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value if item and item.strip()]
        if not cleaned:
            raise ValueError("学习范围至少需要一项")
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("学习范围存在重复项")
        return cleaned


class ReviewDemand(BaseSchema):
    """复习策略给出的到期窗口（ADR-02 第二层）。"""

    task_id: str = Field(min_length=1)
    topic: str = Field(min_length=1)
    due_date: date
    original_due_date: date | None = None
    estimated_minutes: int = Field(default=15, ge=SLOT_STEP_MINUTES, le=180)


def migrate_topic_kind(value):
    return "new" if value == "prerequisite" else value


ContentKind = Annotated[Literal["weak", "new", "important", "difficult"], BeforeValidator(migrate_topic_kind)]
TaskKind = Annotated[Literal["review", "weak", "new", "important", "difficult", "practice"], BeforeValidator(migrate_topic_kind)]


class ContentItem(BaseSchema):
    """学习范围内可排入计划的知识点。"""

    topic: str = Field(min_length=1)
    activity: Literal["learn", "exercise"] = "learn"
    auto_estimate: bool = False
    allow_split: bool = True
    kind: ContentKind
    estimated_minutes: int = Field(default=30, ge=SLOT_STEP_MINUTES, le=180)


class DraftCreateRequest(BaseSchema):
    week_start: date = Field(description="计划周起始日，必须是周一")
    goal: PlanGoal
    review_demands: list[ReviewDemand] = Field(default_factory=list)
    content_items: list[ContentItem] = Field(default_factory=list)
    data_revision: str = "data-1"
    policy_version: str = "policy-greedy-1"

    @field_validator("week_start")
    @classmethod
    def _monday(cls, value: date) -> date:
        if value.weekday() != 0:
            raise ValueError("weekStart 必须是周一")
        return value


class DraftUpdateRequest(BaseSchema):
    """编辑草案。未提供的字段沿用上一次输入。"""

    goal: PlanGoal | None = None
    review_demands: list[ReviewDemand] | None = None
    content_items: list[ContentItem] | None = None


class ConfirmRequest(BaseSchema):
    plan_version_id: int | None = Field(
        default=None, description="客户端认定的草案所属版本；提供时与草案不一致返回 409"
    )
    expected_version: Annotated[int | None, Field(description="客户端认为的现行计划版本；首次为 null")]
    submission_id: str = Field(min_length=1, max_length=256, description="幂等提交标识")


class PlanTask(BaseSchema):
    activity: Literal["learn", "exercise"] = "learn"
    task_id: str
    task_date: date = Field(serialization_alias="date", validation_alias="date")
    start: str
    end: str
    kind: TaskKind
    topic: str
    estimated_minutes: int
    reason: str
    original_due_date: date | None = None

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class UncoveredTask(BaseSchema):
    topic: str
    kind: TaskKind
    original_due_date: date | None = None
    reason: str = "本周未覆盖"


class PlanDraftOut(BaseSchema):
    draft_id: str
    course_id: str
    status: Literal["draft", "confirmed", "rejected"]
    draft_revision: int
    base_active_plan_version_id: int | None
    data_revision: str
    policy_version: str
    week_start: date
    weekly_budget_minutes: int
    capacity_minutes: int
    buffer_minutes: int
    scheduled_minutes: int
    tasks: list[PlanTask]
    uncovered: list[UncoveredTask]
    warnings: list[str]


class ConfirmedPlanOut(BaseSchema):
    plan_version_id: int
    course_id: str
    draft_id: str
    superseded_plan_version_id: int | None
    expected_version: int | None
    data_revision: str
    policy_version: str
    tasks: list[PlanTask]
    uncovered: list[UncoveredTask]
    confirmed_at: datetime
    submission_id: str
    replay: bool = Field(default=False, description="true 表示本次是按 submissionId 返回的既有结果")


class TaskEdit(BaseSchema):
    version: int
    position: int | None = Field(default=None, ge=0)
    remove: bool = False
    topic: str = ""
    kind: TaskKind = "new"
    day: date | None = None
    start: str = Field(default="09:00", pattern=TIME_PATTERN)
    minutes: int = Field(default=30, ge=1, le=1440)


class ActivePlanOut(BaseSchema):
    exam_date: date | None = None
    course_id: str
    has_active_plan: bool
    plan_version_id: int | None = None
    data_revision: str | None = None
    policy_version: str | None = None
    tasks: list[PlanTask] = Field(default_factory=list)
    uncovered: list[UncoveredTask] = Field(default_factory=list)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class PlanConflict(Exception):
    """携带 HTTP 状态码的业务冲突。"""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message

    def detail(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message}


class PlanRuleViolation(ValueError):
    """目标或时段不满足 BR-15 的硬约束。"""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message

    def detail(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message}


class ScheduleResult(BaseModel):
    tasks: list[PlanTask] = Field(default_factory=list)
    uncovered: list[UncoveredTask] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    capacity_minutes: int = 0
    buffer_minutes: int = 0
    scheduled_minutes: int = 0


__all__ = [
    "ActivePlanOut",
    "AvailabilityWindow",
    "BUFFER_RATIO",
    "ConfirmRequest",
    "ConfirmedPlanOut",
    "ContentItem",
    "ContentKind",
    "DraftCreateRequest",
    "DraftUpdateRequest",
    "HORIZON_DAYS",
    "MAX_WEEKLY_HOURS",
    "MIN_WEEKLY_HOURS",
    "PLAN_TASK_KINDS",
    "PlanConflict",
    "PlanDraftOut",
    "PlanGoal",
    "PlanRuleViolation",
    "PlanTask",
    "ReviewDemand",
    "SLOT_STEP_MINUTES",
    "ScheduleResult",
    "TaskKind",
    "UncoveredTask",
    "to_hhmm",
    "to_minutes",
    "utc_now",
]

PLAN_TASK_KINDS: tuple[str, ...] = ("review", "weak", "new", "important", "difficult", "practice")

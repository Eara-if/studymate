"""SM-04：目标、可用时段与计划确认（IF01）。

分层生成见 ADR-02：可用时段（用户输入）→ 到期复习（复习策略）→ 贪心装槽
（紧迫性、前置条件、负荷）。模块内的规则与排程逻辑不依赖 Web 框架，便于
用 P01 的 24 组边界时间表直接做单元测试。
"""

from .models import (
    AvailabilityWindow,
    ConfirmRequest,
    ConfirmedPlanOut,
    ContentItem,
    DraftCreateRequest,
    DraftUpdateRequest,
    PlanConflict,
    PlanDraftOut,
    PlanGoal,
    PlanRuleViolation,
    ReviewDemand,
)
from .store import PlanStore, get_store

__all__ = [
    "AvailabilityWindow",
    "ConfirmRequest",
    "ConfirmedPlanOut",
    "ContentItem",
    "DraftCreateRequest",
    "DraftUpdateRequest",
    "PlanConflict",
    "PlanDraftOut",
    "PlanGoal",
    "PlanRuleViolation",
    "PlanStore",
    "ReviewDemand",
    "get_store",
]

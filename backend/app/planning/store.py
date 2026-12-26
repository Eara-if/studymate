"""Transactional plan storage. The authenticated learner owns each draft and version."""
from datetime import timezone
from uuid import uuid4

from pydantic import BaseModel
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..access import CurrentUser, DB
from ..models import Course, PlanDraftRow, PlanVersionRow, User
from ..learning import diagnostics
from ..reports.aggregation import SHANGHAI
from .adaptive import adaptive
from . import scheduler
from .models import (
    MAX_WEEKLY_MINUTES, ActivePlanOut, ConfirmRequest, ConfirmedPlanOut, DraftCreateRequest,
    DraftUpdateRequest, PlanConflict, PlanDraftOut, ScheduleResult, utc_now,
)
from .rules import validate_goal


class Draft(BaseModel):
    request: DraftCreateRequest
    result: ScheduleResult
    revision: int = 1
    base: int | None = None
    status: str = "draft"


class PlanStore:
    def __init__(self, db: Session, user: str):
        self.db = db
        self.user = user

    def _lock(self):
        # Serialize this learner's edits, including first-ever confirmations.
        if self.db.get_bind().dialect.name == "sqlite":
            self.db.execute(update(User).where(User.id == self.user).values(id=User.id))
        else:
            self.db.get(User, self.user, with_for_update=True)

    def _row(self, draft_id):
        row = self.db.scalar(select(PlanDraftRow).where(
            PlanDraftRow.id == draft_id, PlanDraftRow.user_id == self.user
        ).execution_options(populate_existing=True))
        if row is None:
            raise PlanConflict(404, "E_DRAFT_NOT_FOUND", "草案不存在")
        return row

    def draft_course(self, draft_id):
        return self._row(draft_id).course_id

    def _versions(self, course_id):
        return select(PlanVersionRow).where(PlanVersionRow.user_id == self.user,
                                            PlanVersionRow.course_id == course_id)

    def _active(self, course_id):
        return self.db.scalar(self._versions(course_id).order_by(PlanVersionRow.id.desc()).limit(1))

    def weekly_plans(self, week, exclude_course=None):
        latest = (select(func.max(PlanVersionRow.id))
                  .where(PlanVersionRow.user_id == self.user)
                  .group_by(PlanVersionRow.course_id))
        if exclude_course is not None:
            latest = latest.where(PlanVersionRow.course_id != exclude_course)
        rows = self.db.execute(select(Course.title, PlanDraftRow.payload)
            .select_from(PlanVersionRow)
            .join(PlanDraftRow, PlanDraftRow.id == PlanVersionRow.draft_id)
            .join(Course, Course.id == PlanVersionRow.course_id)
            .where(PlanVersionRow.id.in_(latest), PlanDraftRow.user_id == self.user,
                   Course.archived.is_(False)))
        for title, payload in rows:
            draft = Draft.model_validate(payload)
            if draft.request.week_start == week:
                yield title, draft

    def _schedule(self, course_id, request):
        goal = request.goal
        warnings = validate_goal(goal, request.week_start)
        windows = list(goal.availability)
        total = goal.capacity_minutes
        for title, other in self.weekly_plans(request.week_start, course_id):
            total += other.request.goal.capacity_minutes
            reduced = scheduler.subtract_tasks(windows, other.result.tasks)
            if reduced != windows:
                warnings.append(f"已避开与《{title}》在用任务重叠的时段。")
            windows = reduced
        if goal.weekly_budget_minutes is not None and total > MAX_WEEKLY_MINUTES:
            warnings.append(f"本周跨课程预算合计 {total} 分钟，超过一周总时长。")
        goal = goal.model_copy(update={"availability": windows})
        args = goal, request.week_start, request.review_demands, request.content_items, warnings
        if request.policy_version == "adaptive-v1":
            now = utc_now()
            local = now.astimezone(SHANGHAI)
            cutoff = ((local.date()-request.week_start).days*1440 + local.hour*60 + local.minute
                      + int(bool(local.second or local.microsecond)))
            result = adaptive(*args, cutoff=cutoff, mastery=diagnostics(self.db, self.user, course_id, now))
        else:
            result = scheduler.build_schedule(*args)
        return result

    def _save(self, row, draft):
        row.payload = draft.model_dump(mode="json")
        out = self._out(row, draft)
        self.db.add(row)
        self.db.commit()
        return out

    def create_draft(self, course_id: str, payload: DraftCreateRequest):
        self._lock()
        active = self._active(course_id)
        draft = Draft(request=payload, result=self._schedule(course_id, payload),
                      base=active.id if active else None)
        return self._save(PlanDraftRow(id=uuid4().hex, user_id=self.user, course_id=course_id), draft)

    def get_draft(self, draft_id):
        row = self._row(draft_id)
        return self._out(row, Draft.model_validate(row.payload))

    @staticmethod
    def _check(draft, if_match):
        if draft.status != "draft":
            raise PlanConflict(409, "E_DRAFT_NOT_DRAFT", "该草案已处理")
        if draft.revision != if_match:
            raise PlanConflict(412, "E_DRAFT_REVISION_STALE", "草案已被其他操作修改，请刷新后再试")

    def update_draft(self, draft_id: str, payload: DraftUpdateRequest, if_match: int):
        self._lock()
        row = self._row(draft_id)
        draft = Draft.model_validate(row.payload)
        self._check(draft, if_match)
        for field in ("goal", "review_demands", "content_items"):
            value = getattr(payload, field)
            if value is not None:
                setattr(draft.request, field, value)
        draft.result = self._schedule(row.course_id, draft.request)
        draft.revision += 1
        return self._save(row, draft)

    def reject(self, draft_id, if_match):
        self._lock()
        row = self._row(draft_id)
        draft = Draft.model_validate(row.payload)
        self._check(draft, if_match)
        draft.status = "rejected"
        return self._save(row, draft)

    def confirm(self, draft_id: str, payload: ConfirmRequest, if_match: int):
        try:
            self._lock()
            row = self._row(draft_id)
            draft = Draft.model_validate(row.payload)
            version = self.db.scalar(self._versions(row.course_id).where(
                PlanVersionRow.submission_id == payload.submission_id))
            replay = version is not None
            if replay:
                if (version.draft_id != draft_id or payload.expected_version != draft.base
                        or if_match != draft.revision or payload.plan_version_id not in (None, draft.base)):
                    raise PlanConflict(409, "E_SUBMISSION_CONFLICT", "该提交编号已用于其他确认请求")
            else:
                self._check(draft, if_match)
                if draft.request.policy_version == "adaptive-v1" and not draft.result.tasks:
                    raise PlanConflict(409, "E_EMPTY_PLAN", "没有排入任务，请调整时段后重新生成。")
                if payload.plan_version_id not in (None, draft.base):
                    raise PlanConflict(409, "E_PLAN_VERSION_MISMATCH", "计划版本与草案不一致")
                active = self._active(row.course_id)
                if payload.expected_version != draft.base or draft.base != (active.id if active else None):
                    raise PlanConflict(409, "E_PLAN_VERSION_CONFLICT", "现行计划已更新，请重新生成草案")
                for title, other in self.weekly_plans(draft.request.week_start, row.course_id):
                    if any(a.task_date == b.task_date and a.start < b.end and b.start < a.end
                           for a in draft.result.tasks for b in other.result.tasks):
                        raise PlanConflict(409, "E_COURSE_TIME_CONFLICT",
                                           f"《{title}》已占用草案中的时段，请重新生成草案。")
                version = self._commit_confirmation(row, draft, payload)
            at = version.confirmed_at
            output = ConfirmedPlanOut(
                plan_version_id=version.id, course_id=row.course_id, draft_id=row.id,
                superseded_plan_version_id=draft.base, expected_version=draft.base,
                data_revision=draft.request.data_revision, policy_version=draft.request.policy_version,
                tasks=draft.result.tasks, uncovered=draft.result.uncovered,
                confirmed_at=at if at.tzinfo else at.replace(tzinfo=timezone.utc),
                submission_id=version.submission_id, replay=replay)
            self.db.commit()
            return output, not replay
        except Exception:
            self.db.rollback()
            raise

    def _commit_confirmation(self, row, draft, payload):
        draft.status = "confirmed"
        row.payload = draft.model_dump(mode="json")
        version = PlanVersionRow(user_id=self.user, course_id=row.course_id, draft_id=row.id,
                                 submission_id=payload.submission_id, confirmed_at=utc_now())
        self.db.add(version)
        self.db.flush()
        return version

    def get_active(self, course_id):
        version = self._active(course_id)
        if version is None:
            return ActivePlanOut(course_id=course_id, has_active_plan=False)
        draft = Draft.model_validate(self._row(version.draft_id).payload)
        return ActivePlanOut(course_id=course_id, has_active_plan=True, plan_version_id=version.id,
                             data_revision=draft.request.data_revision, policy_version=draft.request.policy_version,
                             tasks=draft.result.tasks, uncovered=draft.result.uncovered)

    @staticmethod
    def _out(row, draft):
        return PlanDraftOut(draft_id=row.id, course_id=row.course_id, status=draft.status,
                            draft_revision=draft.revision, base_active_plan_version_id=draft.base,
                            data_revision=draft.request.data_revision, policy_version=draft.request.policy_version,
                            week_start=draft.request.week_start,
                            weekly_budget_minutes=draft.request.goal.capacity_minutes,
                            **draft.result.model_dump())


def get_store(db: DB, user: CurrentUser) -> PlanStore:
    return PlanStore(db, user)

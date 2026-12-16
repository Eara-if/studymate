from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from .models import AiJob, BudgetMonth
from .provider import MONTHLY_LIMIT, MONTHLY_WARNING

SHANGHAI = ZoneInfo("Asia/Shanghai")


def month_of(instant: datetime) -> str:
    return instant.astimezone(SHANGHAI).strftime("%Y-%m")


def day_bounds(instant: datetime) -> tuple[datetime, datetime]:
    start = instant.astimezone(SHANGHAI).replace(hour=0, minute=0, second=0, microsecond=0)
    return start, start + timedelta(days=1)


def reserve(db: Session, month: str, amount: int) -> tuple[bool, bool]:
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else postgres_insert
    db.execute(insert(BudgetMonth).values(month=month, reserved=0, settled=0)
               .on_conflict_do_nothing(index_elements=[BudgetMonth.month]))
    # The conditional update locks and checks the same month row atomically.
    total = db.scalar(
        update(BudgetMonth).where(BudgetMonth.month == month,
                                 BudgetMonth.reserved + BudgetMonth.settled + amount <= MONTHLY_LIMIT)
        .values(reserved=BudgetMonth.reserved + amount)
        .returning(BudgetMonth.reserved + BudgetMonth.settled)
    )
    return total is not None, total is not None and total >= MONTHLY_WARNING


def close_reservation(db: Session, job: AiJob, charge: int | None = None):
    if job.usage_status not in {"reserved", "unknown"}:
        return
    db.execute(update(BudgetMonth).where(BudgetMonth.month == job.budget_month)
               .values(reserved=BudgetMonth.reserved - job.reserved_amount,
                       settled=BudgetMonth.settled + (charge or 0)))
    job.usage_status = "released" if charge is None else "settled"

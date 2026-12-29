"""Track accelerated reviews and bring existing open tasks into the exam window."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from alembic import op
import sqlalchemy as sa

revision = "0018_exam_review"
down_revision = "0017_plan_exams"


def upgrade():
    op.add_column("review_tasks", sa.Column("exam_state", sa.String(8)))
    db = op.get_bind()
    now = datetime.now(timezone.utc)
    today = now.astimezone(ZoneInfo("Asia/Shanghai")).date()
    # Use the same learner/course key as the application. Before 0017 the
    # assessment date was stored only in the first confirmed plan.
    meta = sa.MetaData()
    tasks, exams, versions, drafts, events = (
        sa.Table(name, meta, autoload_with=db, resolve_fks=False)
        for name in ("review_tasks", "plan_exams", "plan_versions", "plan_drafts", "learning_events")
    )
    legacy = (sa.select(drafts.c.payload["request"]["goal"]["exam_date"].as_string())
              .join_from(versions, drafts, drafts.c.id == versions.c.draft_id)
              .where(versions.c.user_id == tasks.c.user_id, versions.c.course_id == tasks.c.course_id,
                     drafts.c.user_id == tasks.c.user_id, drafts.c.course_id == tasks.c.course_id)
              .order_by(versions.c.id).limit(1).scalar_subquery())
    query = (sa.select(tasks.c.id, tasks.c.user_id, tasks.c.course_id, tasks.c.due,
                       exams.c.exam_date, legacy.label("legacy_date"))
             .select_from(tasks.outerjoin(exams, (exams.c.user_id == tasks.c.user_id)
                                          & (exams.c.course_id == tasks.c.course_id)))
             .where(tasks.c.status == "open"))
    for row in db.execute(query).all():
        exam = row.exam_date or (date.fromisoformat(row.legacy_date) if row.legacy_date else None)
        if not exam or exam <= today:
            continue
        limit = today + timedelta(days=(exam - today).days // 2)
        payload = {"taskId": row.id, "examDate": exam.isoformat()}
        if row.due > limit:
            db.execute(tasks.update().where(tasks.c.id == row.id).values(due=limit, exam_state="check"))
            kind = "reviewExamAdjusted"
            payload["due"] = limit.isoformat()
        else:
            # A later grade correction may restore a longer interval.
            kind = "reviewExamLimit"
            payload["limit"] = limit.isoformat()
        db.execute(events.insert().values(
            user_id=row.user_id, course_id=row.course_id, occurred_at=now, kind=kind, payload=payload))


def downgrade():
    # Leave scheduled dates and their audit events intact.
    op.drop_column("review_tasks", "exam_state")

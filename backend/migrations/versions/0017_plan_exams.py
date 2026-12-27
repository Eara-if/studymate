"""Pin the assessment date per learner and course."""
from alembic import op
import sqlalchemy as sa

revision = "0017_plan_exams"
down_revision = "0016_companion"


def upgrade():
    op.create_table("plan_exams",
                    sa.Column("user_id", sa.String(64), sa.ForeignKey("users.id"), primary_key=True),
                    sa.Column("course_id", sa.String(64), sa.ForeignKey("courses.id"), primary_key=True),
                    sa.Column("exam_date", sa.Date, nullable=False))


def downgrade():
    op.drop_table("plan_exams")

"""Private AI feedback and study cards linked to validated candidates."""
import sqlalchemy as sa
from alembic import op

revision = "0013_ai_study"
down_revision = "0012_community"


def upgrade():
    op.create_table(
        "ai_study_marks",
        sa.Column("job_id", sa.String(64), sa.ForeignKey("ai_jobs.id"), primary_key=True),
        sa.Column("item_id", sa.String(64), primary_key=True),
        sa.Column("feedback", sa.String(16)),
        sa.Column("saved_at", sa.DateTime(timezone=True)),
    )


def downgrade():
    op.drop_table("ai_study_marks")

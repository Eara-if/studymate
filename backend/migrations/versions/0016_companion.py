"""Versioned check-ins and last visible visit."""
from alembic import op
import sqlalchemy as sa

revision = "0016_companion"
down_revision = "0015_question_checks"


def upgrade():
    op.create_table("plan_checks",
                    sa.Column("version_id", sa.Integer, sa.ForeignKey("plan_versions.id"), primary_key=True),
                    sa.Column("position", sa.Integer, primary_key=True),
                    sa.Column("studied_on", sa.Date, nullable=False))
    op.create_table("companion_visits",
                    sa.Column("user_id", sa.String(64), sa.ForeignKey("users.id"), primary_key=True),
                    sa.Column("last_day", sa.Date, nullable=False))


def downgrade():
    op.drop_table("companion_visits")
    op.drop_table("plan_checks")

"""Independent reviewer sign-offs for explicitly contributed public questions."""
import sqlalchemy as sa
from alembic import op

revision = "0015_question_checks"
down_revision = "0014_circles"


def upgrade():
    op.create_table(
        "question_checks",
        sa.Column("post_id", sa.String(64), sa.ForeignKey("discussion_posts.id"), primary_key=True),
        sa.Column("reviewer_id", sa.String(64), sa.ForeignKey("accounts.user_id"), primary_key=True),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.add_column("discussion_flags", sa.Column("reason", sa.String(300)))


def downgrade():
    op.drop_column("discussion_flags", "reason")
    op.drop_table("question_checks")

"""Independent study circles. Existing rows keep their original audience."""
import sqlalchemy as sa
from alembic import op

revision = "0014_circles"
down_revision = "0013_ai_study"


def upgrade():
    op.create_table(
        "circles",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("owner_id", sa.String(64), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("name", sa.String(48), nullable=False),
        sa.Column("slug", sa.String(192), nullable=False, unique=True),
        sa.Column("intro", sa.String(300), nullable=False),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("notice", sa.String(300), nullable=False),
        sa.Column("question", sa.String(120), nullable=False),
        sa.Column("answers", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "circle_members",
        sa.Column("circle_id", sa.String(32), sa.ForeignKey("circles.id"), primary_key=True),
        sa.Column("user_id", sa.String(64), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("alias_id", sa.String(32), nullable=False, unique=True),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("retry_at", sa.DateTime(timezone=True)),
    )
    op.add_column("discussion_posts", sa.Column("circle_id", sa.String(32)))
    op.add_column("discussion_posts", sa.Column("details", sa.JSON()))
    op.create_index("ix_discussion_posts_circle_id", "discussion_posts", ["circle_id"])
    op.create_table(
        "circle_decisions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("post_id", sa.String(64), sa.ForeignKey("discussion_posts.id"), nullable=False),
        sa.Column("reviewer_id", sa.String(64), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("decision", sa.String(16), nullable=False),
        sa.Column("reason", sa.String(300), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT COUNT(*) FROM circles")):
        raise RuntimeError("Export and retire circles before reverting audience isolation")
    op.drop_index("ix_discussion_posts_circle_id", table_name="discussion_posts")
    op.drop_table("circle_decisions")
    op.drop_column("discussion_posts", "details")
    op.drop_column("discussion_posts", "circle_id")
    op.drop_table("circle_members")
    op.drop_table("circles")

"""Optional community settings, moderation and contribution history."""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"


def upgrade():
    op.create_table("community_profiles",
        sa.Column("user_id", sa.String(64), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("enabled", sa.Boolean, nullable=False),
        sa.Column("nickname", sa.String(30), nullable=False),
        sa.Column("share", sa.Boolean, nullable=False),
        sa.Column("comment", sa.Boolean, nullable=False),
        sa.Column("ranking", sa.Boolean, nullable=False))
    op.create_table("discussion_posts",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.String(64), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("submission_id", sa.String(64), nullable=False),
        sa.Column("parent_id", sa.String(64), sa.ForeignKey("discussion_posts.id")),
        sa.Column("nickname", sa.String(30), nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("licensed", sa.Boolean, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "submission_id", name="uq_discussion_submission"))
    op.create_table("contributions",
        sa.Column("post_id", sa.String(64), sa.ForeignKey("discussion_posts.id"), primary_key=True),
        sa.Column("delta", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.String(64), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("discussion_flags",
        sa.Column("post_id", sa.String(64), sa.ForeignKey("discussion_posts.id"), primary_key=True),
        sa.Column("user_id", sa.String(64), sa.ForeignKey("users.id"), primary_key=True))


def downgrade():
    for table in ("discussion_flags", "contributions", "discussion_posts", "community_profiles"):
        op.drop_table(table)

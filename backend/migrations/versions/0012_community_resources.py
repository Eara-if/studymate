"""Course resources and one-time assignment of an existing reviewer."""
import logging
import os

from alembic import op
import sqlalchemy as sa

revision = "0012_community"
down_revision = "sm06_ai"


def upgrade():
    for name, size in (("course_id", 64), ("title", 100), ("fingerprint", 64), ("review_reason", 300)):
        op.add_column("discussion_posts", sa.Column(name, sa.String(size)))
    op.add_column("discussion_flags", sa.Column("resolved", sa.Boolean(), nullable=False,
                                               server_default=sa.false()))
    op.create_table(
        "community_files",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("post_id", sa.String(64), sa.ForeignKey("discussion_posts.id"), nullable=False),
        sa.Column("path", sa.String(300), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
    )
    op.create_index("ix_community_files_post_id", "community_files", ["post_id"])
    reviewers = op.create_table(
        "community_reviewers",
        sa.Column("user_id", sa.String(64), sa.ForeignKey("accounts.user_id"), primary_key=True),
    )
    op.create_table(
        "community_reviews",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("post_id", sa.String(64), sa.ForeignKey("discussion_posts.id"), nullable=False),
        sa.Column("reviewer_id", sa.String(64), sa.ForeignKey("accounts.user_id"), nullable=False),
        sa.Column("decision", sa.String(16), nullable=False),
        sa.Column("reason", sa.String(300), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    # Never reserve a role for someone who might register this name in the future.
    username = os.getenv("STUDYMATE_INITIAL_REVIEWER", "").strip().lower()
    if username:
        db = op.get_bind()
        uid = db.scalar(sa.text("SELECT user_id FROM accounts WHERE username = :name"), {"name": username})
        if uid:
            db.execute(reviewers.insert().values(user_id=uid))
        else:
            logging.warning("Initial reviewer account missing. Use app.community.moderate grant.")


def downgrade():
    # Legacy code has no course filter. Never expose course descriptions on rollback.
    op.execute("UPDATE discussion_posts SET status='withdrawn' WHERE course_id IS NOT NULL")
    for table in ("community_reviews", "community_reviewers", "community_files"):
        op.drop_table(table)
    op.drop_column("discussion_flags", "resolved")
    for name in ("review_reason", "fingerprint", "title", "course_id"):
        op.drop_column("discussion_posts", name)

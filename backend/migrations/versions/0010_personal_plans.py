"""Individual plan drafts, immutable confirmations and password accounts."""
from alembic import op
import sqlalchemy as sa

revision = "0010"
down_revision = "0009"


def upgrade():
    with op.batch_alter_table("accounts") as batch:
        batch.alter_column("email", existing_type=sa.String(320), nullable=True)
        batch.add_column(sa.Column("username", sa.String(32)))
        batch.add_column(sa.Column("nickname", sa.String(32)))
        batch.add_column(sa.Column("recovery_digest", sa.String(64)))
        batch.add_column(sa.Column("profile", sa.JSON()))
        batch.create_unique_constraint("uq_account_username", ["username"])
    op.create_table("plan_drafts",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.String(64), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("course_id", sa.String(64), sa.ForeignKey("courses.id"), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False))
    op.create_table("plan_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.String(64), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("course_id", sa.String(64), sa.ForeignKey("courses.id"), nullable=False),
        sa.Column("draft_id", sa.String(32), sa.ForeignKey("plan_drafts.id"), unique=True, nullable=False),
        sa.Column("submission_id", sa.String(256), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "course_id", "submission_id"))
    op.create_index("ix_plan_active", "plan_versions", ["user_id", "course_id", "id"])


def downgrade():
    db = op.get_bind()
    if db.scalar(sa.text("SELECT count(*) FROM accounts WHERE username IS NOT NULL")):
        raise RuntimeError("Export username accounts before downgrading to email-only storage.")
    op.drop_table("plan_versions")
    op.drop_table("plan_drafts")
    with op.batch_alter_table("accounts") as batch:
        batch.drop_constraint("uq_account_username", type_="unique")
        for field in ("profile", "recovery_digest", "nickname", "username"):
            batch.drop_column(field)
        batch.alter_column("email", existing_type=sa.String(320), nullable=False)

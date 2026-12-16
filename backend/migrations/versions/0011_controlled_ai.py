"""Persist AI consent, monthly budget and recoverable generation jobs."""
from alembic import op
import sqlalchemy as sa

revision = "sm06_ai"
down_revision = "0010"


def upgrade():
    op.create_table(
        "ai_consents",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.String(64), sa.ForeignKey("users.id"), nullable=False, unique=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("disclosure_version", sa.Integer(), nullable=False),
        sa.Column("provider_name", sa.String(24), nullable=False),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "ai_budget_months",
        sa.Column("month", sa.String(7), primary_key=True),
        sa.Column("reserved", sa.BigInteger(), nullable=False),
        sa.Column("settled", sa.BigInteger(), nullable=False),
    )
    op.create_table(
        "ai_jobs",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.String(64), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("course_id", sa.String(64), sa.ForeignKey("courses.id"), nullable=False),
        sa.Column("purpose", sa.String(24), nullable=False),
        sa.Column("submission_id", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("request", sa.JSON(), nullable=False),
        sa.Column("source_digest", sa.String(64)),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("reason", sa.String(64)),
        sa.Column("result", sa.JSON()),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("failed_pages", sa.JSON(), nullable=False),
        sa.Column("provider", sa.JSON()),
        sa.Column("usage", sa.JSON()),
        sa.Column("usage_status", sa.String(16), nullable=False),
        sa.Column("budget_month", sa.String(7), sa.ForeignKey("ai_budget_months.month")),
        sa.Column("reserved_amount", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.Column("invocation_id", sa.String(64), unique=True),
        sa.Column("lease_version", sa.Integer(), nullable=False),
        sa.Column("leased_until", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("user_id", "purpose", "submission_id", name="uq_ai_job_submission"),
    )
    op.create_index("ix_ai_jobs_claim", "ai_jobs", ["status", "leased_until", "created_at"])
    op.create_index("ix_ai_jobs_explanations", "ai_jobs", ["user_id", "purpose", "sent_at"])


def downgrade():
    op.drop_table("ai_jobs")
    op.drop_table("ai_budget_months")
    op.drop_table("ai_consents")

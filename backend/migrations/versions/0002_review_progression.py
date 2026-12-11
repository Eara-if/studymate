"""Record fixed-interval review progress."""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("review_tasks") as batch:
        batch.add_column(sa.Column("streak", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("completion_attempt", sa.String(64), nullable=True))
        batch.create_unique_constraint("uq_review_completion_attempt", ["completion_attempt"])
        batch.create_foreign_key("fk_review_completion_attempt", "attempts", ["completion_attempt"], ["id"])
    with op.batch_alter_table("review_tasks") as batch:
        batch.alter_column("streak", server_default=None, existing_type=sa.Integer())


def downgrade():
    with op.batch_alter_table("review_tasks") as batch:
        batch.drop_constraint("fk_review_completion_attempt", type_="foreignkey")
        batch.drop_constraint("uq_review_completion_attempt", type_="unique")
        batch.drop_column("completion_attempt")
        batch.drop_column("streak")

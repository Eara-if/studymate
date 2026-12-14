"""Personal course archive and public course selections."""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade():
    op.add_column("courses", sa.Column("archived", sa.Boolean, nullable=False, server_default=sa.false()))
    op.create_table("enrollments",
                    sa.Column("user_id", sa.String(64), sa.ForeignKey("users.id"), primary_key=True),
                    sa.Column("course_id", sa.String(64), sa.ForeignKey("courses.id"), primary_key=True))


def downgrade():
    op.drop_table("enrollments")
    with op.batch_alter_table("courses") as batch:
        batch.drop_column("archived")

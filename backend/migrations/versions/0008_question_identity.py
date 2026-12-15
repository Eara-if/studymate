"""Link corrected answer keys to their original question without rewriting old attempts."""
import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade():
    op.add_column("question_versions", sa.Column("root_version_id", sa.String(64), nullable=True))


def downgrade():
    with op.batch_alter_table("question_versions") as batch:
        batch.drop_column("root_version_id")

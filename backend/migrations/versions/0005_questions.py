"""Optional public presentation fields for versioned questions."""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"


def upgrade():
    op.add_column("question_versions", sa.Column("prompt", sa.JSON, nullable=True))


def downgrade():
    with op.batch_alter_table("question_versions") as batch:
        batch.drop_column("prompt")

"""Versioned source documents."""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"


def upgrade():
    op.create_table("material_versions",
                    sa.Column("id", sa.String(64), primary_key=True),
                    sa.Column("material_id", sa.String(64), sa.ForeignKey("materials.id"), nullable=False),
                    sa.Column("revision", sa.Integer, nullable=False),
                    sa.Column("filename", sa.String(200), nullable=False),
                    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
                    sa.Column("original", sa.LargeBinary, nullable=False),
                    sa.Column("pages", sa.JSON, nullable=False),
                    sa.Column("outcome", sa.JSON, nullable=False),
                    sa.UniqueConstraint("material_id", "revision", name="uq_material_revision"))


def downgrade():
    op.drop_table("material_versions")

"""Store uploaded images in Postgres for serverless deployments."""
from alembic import op
from sqlalchemy import inspect
import sqlalchemy as sa

revision = "0003_stored_images"
down_revision = "0002_authority_subcategory"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 0001 uses metadata.create_all, so a fresh database may already have it.
    if not inspect(op.get_bind()).has_table("stored_images"):
        op.create_table(
            "stored_images",
            sa.Column("key", sa.String(length=32), primary_key=True),
            sa.Column("content", sa.LargeBinary(), nullable=False),
            sa.Column("content_type", sa.String(length=64), nullable=False),
            sa.Column("size_bytes", sa.Integer(), nullable=False),
            sa.Column("sha256", sa.String(length=64), nullable=False),
        )


def downgrade() -> None:
    if inspect(op.get_bind()).has_table("stored_images"):
        op.drop_table("stored_images")

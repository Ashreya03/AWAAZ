"""Add category+subcategory specificity to configured authority rules."""
from alembic import op
from sqlalchemy import inspect
import sqlalchemy as sa

revision = "0002_authority_subcategory"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("authority_rules")}
    if "subcategory_slug" not in columns:
        op.add_column("authority_rules", sa.Column("subcategory_slug", sa.String(length=64), nullable=True))
        op.create_index("ix_authority_rules_subcategory_slug", "authority_rules", ["subcategory_slug"])
    plan_columns = {column["name"] for column in inspector.get_columns("work_plans")}
    if "approval_note" not in plan_columns:
        op.add_column("work_plans", sa.Column("approval_note", sa.Text(), nullable=False, server_default=""))
    if "approved_at" not in plan_columns:
        op.add_column("work_plans", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    columns = {column["name"] for column in inspect(op.get_bind()).get_columns("authority_rules")}
    if "subcategory_slug" in columns:
        op.drop_index("ix_authority_rules_subcategory_slug", table_name="authority_rules")
        op.drop_column("authority_rules", "subcategory_slug")
    plan_columns = {column["name"] for column in inspect(op.get_bind()).get_columns("work_plans")}
    if "approved_at" in plan_columns:
        op.drop_column("work_plans", "approved_at")
    if "approval_note" in plan_columns:
        op.drop_column("work_plans", "approval_note")

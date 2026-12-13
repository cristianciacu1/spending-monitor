"""Initial v1 schema and seed predefined categories

Revision ID: 20261213_0001
Revises:
Create Date: 2026-12-13 15:55:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.constants import PREDEFINED_CATEGORIES

revision: str = "20261213_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "user_profiles",
        sa.Column("user_id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("first_name", sa.Text(), nullable=False),
        sa.Column("initials", sa.String(length=4), nullable=False),
        sa.Column(
            "currency",
            sa.String(length=3),
            nullable=False,
            server_default=sa.text("'EUR'"),
        ),
        sa.Column(
            "default_monthly_target",
            sa.Numeric(precision=12, scale=2),
            nullable=False,
            server_default=sa.text("1500.00"),
        ),
        sa.Column(
            "advisor_tone",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'Direct'"),
        ),
        sa.Column(
            "location_context",
            sa.Text(),
            nullable=False,
            server_default=sa.text("''"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    op.create_table(
        "categories",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("user_profiles.user_id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("short_name", sa.Text(), nullable=False),
        sa.Column("color", sa.String(length=7), nullable=False),
        sa.Column(
            "is_custom",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.create_index("ix_categories_user_id", "categories", ["user_id"])
    op.create_index(
        "uq_categories_user_lower_name",
        "categories",
        ["user_id", sa.text("lower(name)")],
        unique=True,
        postgresql_where=sa.text("user_id IS NOT NULL"),
        sqlite_where=sa.text("user_id IS NOT NULL"),
    )

    op.create_table(
        "monthly_budgets",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("user_profiles.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("month", sa.CHAR(length=7), nullable=False),
        sa.Column("target", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("user_id", "month", name="uq_monthly_budgets_user_month"),
    )

    op.create_table(
        "csv_imports",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("user_profiles.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("file_name", sa.Text(), nullable=False),
        sa.Column("detected_bank", sa.Text(), nullable=True),
        sa.Column("imported_expenses", sa.Integer(), nullable=False),
        sa.Column("excluded_items", sa.Integer(), nullable=False),
        sa.Column("skipped_duplicates", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    op.create_table(
        "transactions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("user_profiles.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "import_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("csv_imports.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("month", sa.CHAR(length=7), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("merchant", sa.Text(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column(
            "category_id",
            sa.Text(),
            sa.ForeignKey("categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "ai_reasoning",
            sa.Text(),
            nullable=False,
            server_default=sa.text("''"),
        ),
        sa.Column("short_reasoning", sa.Text(), nullable=True),
        sa.Column(
            "is_custom_rule",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("dedup_hash", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("user_id", "dedup_hash", name="uq_transactions_user_dedup_hash"),
    )
    op.create_index(
        "ix_transactions_user_month_kind_date",
        "transactions",
        ["user_id", "month", "kind", sa.text("date DESC")],
    )

    # Seed the 8 global predefined categories (user_id = NULL)
    categories_table = sa.table(
        "categories",
        sa.column("id", sa.Text),
        sa.column("user_id", sa.Uuid(as_uuid=True)),
        sa.column("name", sa.Text),
        sa.column("short_name", sa.Text),
        sa.column("color", sa.String(length=7)),
        sa.column("is_custom", sa.Boolean),
    )
    op.bulk_insert(
        categories_table,
        [
            {
                "id": cat["id"],
                "user_id": None,
                "name": cat["name"],
                "short_name": cat["short_name"],
                "color": cat["color"],
                "is_custom": cat["is_custom"],
            }
            for cat in PREDEFINED_CATEGORIES
        ],
    )

    # Lock down direct Supabase PostgREST access while backend (postgres role) retains full access
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table_name in (
            "user_profiles",
            "categories",
            "monthly_budgets",
            "csv_imports",
            "transactions",
        ):
            op.execute(sa.text(f'ALTER TABLE "{table_name}" ENABLE ROW LEVEL SECURITY'))


def downgrade() -> None:
    op.drop_index("ix_transactions_user_month_kind_date", table_name="transactions")
    op.drop_table("transactions")
    op.drop_table("csv_imports")
    op.drop_table("monthly_budgets")
    op.drop_index("uq_categories_user_lower_name", table_name="categories")
    op.drop_index("ix_categories_user_id", table_name="categories")
    op.drop_table("categories")
    op.drop_table("user_profiles")

"""The companies the floor follows."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.create_table(
        "companies",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("ticker", sa.Text, nullable=False, unique=True),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("market", sa.Text, nullable=False),
        sa.Column("sec_id", sa.BigInteger),
        sa.Column("reports", sa.Text, nullable=False),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("hidden_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("market IN ('US', 'IL')", name="companies_market"),
        sa.CheckConstraint("reports IN ('domestic', 'foreign', 'none')", name="companies_reports"),
        sa.CheckConstraint("(reports = 'none') = (sec_id IS NULL)", name="companies_sec_id"),
    )


def downgrade() -> None:
    op.drop_table("companies")

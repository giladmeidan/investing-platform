"""Daily prices of shares and of the dollar, and how the last reading of each went."""

from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"


def moment(name: str, nullable: bool = False) -> sa.Column[datetime]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "price_series",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("symbol", sa.Text, nullable=False, unique=True),
        sa.Column("source", sa.Text),
        sa.Column("name", sa.Text),
        sa.Column("currency", sa.Text),
        sa.Column("cut", sa.Boolean, nullable=False),
        moment("read_at", nullable=True),
        moment("tried_at", nullable=True),
        sa.Column("problem", sa.Text),
        moment("doubted_since", nullable=True),
        sa.Column("doubt", sa.Text),
        sa.Column("doubted_day", sa.Date),
        sa.Column("doubted_value", sa.Numeric),
        sa.CheckConstraint("currency IN ('USD', 'ILS')", name="price_series_currency"),
    )
    op.create_table(
        "prices",
        sa.Column("series_id", sa.Integer, sa.ForeignKey("price_series.id"), primary_key=True),
        sa.Column("day", sa.Date, primary_key=True),
        sa.Column("value", sa.Numeric, nullable=False),
        sa.Column("currency", sa.Text, nullable=False),
        sa.Column("source", sa.Text, nullable=False),
        moment("read_at"),
        sa.CheckConstraint("value > 0", name="prices_value"),
        sa.CheckConstraint("currency IN ('USD', 'ILS')", name="prices_currency"),
    )


def downgrade() -> None:
    op.drop_table("prices")
    op.drop_table("price_series")

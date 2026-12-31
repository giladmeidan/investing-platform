"""What the price is held against the profit with: the profit per share, the splits, and what a
report says about the company's shares. And a daily step for the two indexes.

It only adds tables and a column, and allows more words. No row changes.
"""

from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"

MEASURES = (
    "'sales', 'operating_profit', 'net_profit', 'operating_cash_flow', 'profit_before_tax',"
    " 'other_income'"
)
STEPS = "'dollar', 'reports', 'prices', 'news', 'file', 'announcements'"


def moment(name: str, null: bool = False) -> sa.Column[datetime]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=null)


def upgrade() -> None:
    op.add_column("price_series", moment("splits_read_at", null=True))
    op.create_table(
        "price_splits",
        sa.Column("series_id", sa.Integer, sa.ForeignKey("price_series.id"), primary_key=True),
        sa.Column("day", sa.Date, primary_key=True),
        sa.Column("new_shares", sa.Numeric, nullable=False),
        sa.Column("old_shares", sa.Numeric, nullable=False),
        moment("read_at"),
        sa.CheckConstraint("new_shares > 0 AND old_shares > 0", name="price_splits_shares"),
    )
    op.create_table(
        "report_covers",
        sa.Column("report_id", sa.Integer, sa.ForeignKey("reports.id"), primary_key=True),
        sa.Column("shares", sa.Numeric),
        sa.Column("depositary", sa.Boolean, nullable=False),
        sa.Column("rules", sa.Integer, nullable=False),
        moment("read_at"),
    )
    op.create_table(
        "report_securities",
        sa.Column(
            "report_id", sa.Integer, sa.ForeignKey("report_covers.report_id"), primary_key=True
        ),
        sa.Column("position", sa.Integer, primary_key=True),
        sa.Column("symbol", sa.Text, nullable=False),
        sa.Column("title", sa.Text, nullable=False),
    )
    allow(f"{MEASURES}, 'profit_per_share'", f"{STEPS}, 'indexes'", "what IN ('dollar', 'indexes')")


def downgrade() -> None:
    allow(MEASURES, STEPS, "what = 'dollar'")
    op.drop_table("report_securities")
    op.drop_table("report_covers")
    op.drop_table("price_splits")
    op.drop_column("price_series", "splits_read_at")


def allow(measures: str, steps: str, for_all: str) -> None:
    op.drop_constraint("figures_measure", "figures")
    op.create_check_constraint("figures_measure", "figures", f"measure IN ({measures})")
    op.drop_constraint("floor_steps_what", "floor_steps")
    op.create_check_constraint("floor_steps_what", "floor_steps", f"what IN ({steps})")
    op.drop_constraint("floor_steps_company", "floor_steps")
    op.create_check_constraint(
        "floor_steps_company", "floor_steps", f"({for_all}) = (company_id IS NULL)"
    )

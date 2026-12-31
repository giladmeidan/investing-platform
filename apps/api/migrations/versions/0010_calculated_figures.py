"""The figures that a missing one is calculated from: cash flow since the start of the year, and
the two that give an operating profit.

It only allows more words. No row changes.
"""

from alembic import op

revision = "0010"
down_revision = "0009"

MEASURES = "'sales', 'operating_profit', 'net_profit', 'operating_cash_flow'"


def upgrade() -> None:
    allow(f"{MEASURES}, 'profit_before_tax', 'other_income'", "'year', 'quarter', 'to_date'")


def downgrade() -> None:
    allow(MEASURES, "'year', 'quarter'")


def allow(measures: str, spans: str) -> None:
    op.drop_constraint("figures_measure", "figures")
    op.create_check_constraint("figures_measure", "figures", f"measure IN ({measures})")
    op.drop_constraint("figures_span", "figures")
    op.create_check_constraint("figures_span", "figures", f"span IN ({spans})")

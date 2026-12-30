"""Reports, the figures in them, and how the last reading went."""

from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"


def moment(name: str, nullable: bool = False) -> sa.Column[datetime]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "reports",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=False),
        sa.Column("source", sa.Text, nullable=False),
        sa.Column("sec_id", sa.BigInteger, nullable=False),
        sa.Column("number", sa.Text, nullable=False),
        sa.Column("form", sa.Text, nullable=False),
        sa.Column("filed_on", sa.Date, nullable=False),
        sa.Column("period_end", sa.Date),
        sa.Column("url", sa.Text, nullable=False),
        moment("read_at"),
        sa.UniqueConstraint("company_id", "source", "sec_id", "number"),
    )
    op.create_table(
        "figures",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=False),
        sa.Column("report_id", sa.Integer, sa.ForeignKey("reports.id"), nullable=False),
        sa.Column("measure", sa.Text, nullable=False),
        sa.Column("span", sa.Text, nullable=False),
        sa.Column("label", sa.Text, nullable=False),
        sa.Column("period_start", sa.Date, nullable=False),
        sa.Column("period_end", sa.Date, nullable=False),
        sa.Column("value", sa.Numeric, nullable=False),
        sa.Column("currency", sa.Text, nullable=False),
        sa.Column("stated_until", sa.Date, nullable=False),
        moment("read_at"),
        moment("replaced_at", nullable=True),
        sa.CheckConstraint(
            "measure IN ('sales', 'operating_profit', 'net_profit', 'operating_cash_flow')",
            name="figures_measure",
        ),
        sa.CheckConstraint("span IN ('year', 'quarter')", name="figures_span"),
        sa.CheckConstraint("period_start < period_end", name="figures_period"),
        sa.UniqueConstraint(
            *("report_id", "measure", "span", "period_start", "period_end", "currency", "value")
        ),
    )
    op.create_index(
        "figures_one_current",
        "figures",
        ["company_id", "measure", "span", "period_end"],
        unique=True,
        postgresql_where=sa.text("replaced_at IS NULL"),
    )
    op.create_table(
        "report_readings",
        sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), primary_key=True),
        sa.Column("sec_id", sa.BigInteger, nullable=False),
        sa.Column("company_name", sa.Text),
        sa.Column("coverage", sa.Text),
        moment("read_at", nullable=True),
        moment("tried_at"),
        sa.Column("problem", sa.Text),
        sa.CheckConstraint(
            "coverage IN ('figures', 'unsupported', 'none')", name="report_readings_coverage"
        ),
    )


def downgrade() -> None:
    op.drop_table("report_readings")
    op.drop_table("figures")
    op.drop_table("reports")

"""The news of each company, and how the last reading of it went."""

from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"


def moment(name: str, nullable: bool = False) -> sa.Column[datetime]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def company(primary_key: bool = False) -> sa.Column[int]:
    return sa.Column(
        "company_id",
        sa.Integer,
        sa.ForeignKey("companies.id"),
        primary_key=primary_key,
        nullable=False,
    )


def upgrade() -> None:
    op.create_table(
        "news",
        sa.Column("id", sa.Integer, primary_key=True),
        company(),
        sa.Column("source", sa.Text, nullable=False),
        sa.Column("headline", sa.Text, nullable=False),
        sa.Column("publisher", sa.Text, nullable=False),
        sa.Column("url", sa.Text, nullable=False),
        moment("published_at"),
        moment("read_at"),
        sa.CheckConstraint(
            "url ~* '^https?://[^/?#@:][^/?#@]*([/?#]|$)' AND url !~ '[[:space:][:cntrl:]\\\\]'",
            name="news_url",
        ),
        sa.UniqueConstraint("company_id", "url"),
    )
    op.create_table(
        "news_readings",
        company(primary_key=True),
        sa.Column("source", sa.Text),
        moment("read_at", nullable=True),
        moment("tried_at"),
        sa.Column("problem", sa.Text),
    )


def downgrade() -> None:
    op.drop_table("news_readings")
    op.drop_table("news")

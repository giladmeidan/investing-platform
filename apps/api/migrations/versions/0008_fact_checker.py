"""What the fact checker found on each version of a file, and what a run is doing.

It only adds. Files from before have no checker, and the page says that nobody checked them.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY

revision = "0008"
down_revision = "0007"


def number(
    name: str, *more: sa.ForeignKey, key: bool = False, null: bool = False
) -> sa.Column[int]:
    return sa.Column(name, sa.Integer, *more, primary_key=key, nullable=null)


def words(name: str, null: bool = False) -> sa.Column[str]:
    return sa.Column(name, sa.Text, nullable=null)


def upgrade() -> None:
    op.add_column("file_runs", words("doing", null=True))
    op.create_check_constraint(
        "file_runs_doing",
        "file_runs",
        "doing IN ('reading', 'writing', 'checking', 'correcting')",
    )
    op.add_column("company_files", words("checker", null=True))
    quotes: sa.Column[list[str]] = sa.Column(
        "quotes", ARRAY(sa.Text), nullable=False, server_default="{}"
    )
    op.add_column("file_sentences", quotes)
    op.create_table(
        "file_findings",
        number("file_id", sa.ForeignKey("company_files.id"), key=True),
        number("position", key=True),
        words("section"),
        words("text"),
        words("finding"),
        words("why"),
        sa.Column("quotes", ARRAY(sa.Text), nullable=False),
        words("rewritten", null=True),
        words("second", null=True),
        words("second_why"),
        number("sentence", null=True),
        sa.CheckConstraint(
            "section IN ('business', 'earning', 'changes', 'risks')", name="file_findings_section"
        ),
        sa.CheckConstraint(
            "finding IN ('partly', 'not_supported', 'advice', 'no_quote', 'no_answer')",
            name="file_findings_finding",
        ),
        sa.CheckConstraint(
            "(sentence IS NOT NULL) = (rewritten IS NOT NULL AND second IS NULL)",
            name="file_findings_end",
        ),
        sa.ForeignKeyConstraint(
            ["file_id", "sentence"], ["file_sentences.file_id", "file_sentences.position"]
        ),
    )
    op.create_table(
        "finding_sources",
        number("file_id", key=True),
        number("finding", key=True),
        number("position", key=True),
        number("text_id"),
        number("passage"),
        sa.ForeignKeyConstraint(
            ["file_id", "finding"], ["file_findings.file_id", "file_findings.position"]
        ),
        sa.ForeignKeyConstraint(
            ["text_id", "passage"], ["report_passages.text_id", "report_passages.number"]
        ),
    )


def downgrade() -> None:
    op.drop_table("finding_sources")
    op.drop_table("file_findings")
    op.drop_column("file_sentences", "quotes")
    op.drop_column("company_files", "checker")
    op.drop_column("file_runs", "doing")

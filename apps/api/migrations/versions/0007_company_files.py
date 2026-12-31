"""The analyst's runs, and the versions of each company's file with the sources of each sentence.

The saved state of a run is in tables of LangGraph's own, which `floor/agents/saved.py` makes.
"""

from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"


def moment(name: str, nullable: bool = False) -> sa.Column[datetime]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def number(name: str, *more: sa.ForeignKey, nullable: bool = False) -> sa.Column[int]:
    return sa.Column(name, sa.Integer, *more, nullable=nullable)


def words(name: str, nullable: bool = False) -> sa.Column[str]:
    return sa.Column(name, sa.Text, nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "file_runs",
        sa.Column("id", sa.Text, primary_key=True),
        number("company_id", sa.ForeignKey("companies.id")),
        number("prompts"),
        words("text_ids"),
        words("state"),
        words("problem", nullable=True),
        number("steps_done"),
        number("steps", nullable=True),
        moment("started_at"),
        moment("ended_at", nullable=True),
        sa.CheckConstraint("state IN ('running', 'done', 'failed')", name="file_runs_state"),
        sa.CheckConstraint("(state = 'failed') = (problem IS NOT NULL)", name="file_runs_problem"),
    )
    op.create_index("file_runs_company", "file_runs", ["company_id", "started_at"])
    op.create_table(
        "company_files",
        sa.Column("id", sa.Integer, primary_key=True),
        number("company_id", sa.ForeignKey("companies.id")),
        sa.Column("run_id", sa.Text, sa.ForeignKey("file_runs.id"), nullable=False, unique=True),
        moment("made_at"),
        number("prompts"),
        words("answered_by"),
        words("reader"),
        words("writer"),
        number("left_out"),
        number("withheld"),
    )
    op.create_index("company_files_company", "company_files", ["company_id", "made_at"])
    op.create_table(
        "file_texts",
        sa.Column("file_id", sa.Integer, sa.ForeignKey("company_files.id"), primary_key=True),
        sa.Column("text_id", sa.Integer, sa.ForeignKey("report_texts.id"), primary_key=True),
    )
    op.create_table(
        "file_sentences",
        sa.Column("file_id", sa.Integer, sa.ForeignKey("company_files.id"), primary_key=True),
        sa.Column("position", sa.Integer, primary_key=True),
        words("section"),
        words("text"),
        sa.CheckConstraint(
            "section IN ('business', 'earning', 'changes', 'risks')", name="file_sentences_section"
        ),
    )
    op.create_table(
        "file_sources",
        sa.Column("file_id", sa.Integer, primary_key=True),
        sa.Column("sentence", sa.Integer, primary_key=True),
        sa.Column("position", sa.Integer, primary_key=True),
        number("text_id", nullable=True),
        number("passage", nullable=True),
        number("figure_id", sa.ForeignKey("figures.id"), nullable=True),
        sa.ForeignKeyConstraint(
            ["file_id", "sentence"], ["file_sentences.file_id", "file_sentences.position"]
        ),
        sa.ForeignKeyConstraint(
            ["text_id", "passage"], ["report_passages.text_id", "report_passages.number"]
        ),
        sa.CheckConstraint(
            "num_nonnulls(text_id, passage) = 2 AND figure_id IS NULL"
            " OR num_nonnulls(text_id, passage) = 0 AND figure_id IS NOT NULL",
            name="file_sources_one",
        ),
    )


def downgrade() -> None:
    op.drop_table("file_sources")
    op.drop_table("file_sentences")
    op.drop_table("file_texts")
    op.drop_table("company_files")
    op.drop_table("file_runs")

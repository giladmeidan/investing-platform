"""The owner's questions to the floor and their answers. It only adds."""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0012"  # 0013 and 0014 belong to tasks that are not merged yet


def moment(name: str, null: bool = False) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=null)


def words(name: str, null: bool = False) -> sa.Column[str]:
    return sa.Column(name, sa.Text, nullable=null)


def upgrade() -> None:
    op.create_table(
        "ask_questions",
        sa.Column("id", sa.Text, primary_key=True),
        moment("asked_at"),
        words("question"),
        sa.Column("prompts", sa.Integer, nullable=False),
        words("answered_by"),
        words("reader"),
        words("writer"),
        words("checker"),
        words("state"),
        words("problem", null=True),
        words("doing"),
        sa.Column("steps_done", sa.Integer, nullable=False),
        sa.Column("steps", sa.Integer),
        moment("ended_at", null=True),
        words("outcome", null=True),
        sa.Column("advice", sa.Boolean, nullable=False),
        sa.Column("searched", sa.ARRAY(sa.Text), nullable=False),
        sa.Column("unseen", sa.ARRAY(sa.Text), nullable=False),
        sa.Column("withheld", sa.Integer, nullable=False),
        moment("hidden_at", null=True),
        sa.CheckConstraint("state IN ('running', 'done', 'failed')", name="ask_questions_state"),
        sa.CheckConstraint(
            "(state = 'failed') = (problem IS NOT NULL)", name="ask_questions_problem"
        ),
        sa.CheckConstraint(
            "outcome IN ('answered', 'partly', 'unseen', 'nothing_stood')",
            name="ask_questions_outcome",
        ),
        sa.CheckConstraint("(state = 'done') = (outcome IS NOT NULL)", name="ask_questions_end"),
    )
    op.create_index("ask_questions_asked", "ask_questions", ["asked_at"])
    op.create_table(
        "ask_sentences",
        sa.Column("question_id", sa.Text, sa.ForeignKey("ask_questions.id"), primary_key=True),
        sa.Column("position", sa.Integer, primary_key=True),
        sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=False),
        words("side"),
        words("text"),
        sa.Column("quotes", sa.ARRAY(sa.Text), nullable=False),
        words("finding", null=True),
        words("why"),
        sa.CheckConstraint("side IN ('none', 'for', 'against')", name="ask_sentences_side"),
        sa.CheckConstraint(
            "finding IN ('partly', 'not_supported', 'advice', 'no_quote', 'no_answer', 'by_code')",
            name="ask_sentences_finding",
        ),
    )
    op.create_table(
        "ask_sources",
        sa.Column("question_id", sa.Text, primary_key=True),
        sa.Column("sentence", sa.Integer, primary_key=True),
        sa.Column("position", sa.Integer, primary_key=True),
        sa.Column("text_id", sa.Integer),
        sa.Column("passage", sa.Integer),
        sa.Column("announcement_id", sa.Integer),
        sa.Column("announced", sa.Integer),
        sa.Column("figure_id", sa.Integer, sa.ForeignKey("figures.id")),
        words("url", null=True),
        sa.ForeignKeyConstraint(
            ["question_id", "sentence"], ["ask_sentences.question_id", "ask_sentences.position"]
        ),
        sa.ForeignKeyConstraint(
            ["text_id", "passage"], ["report_passages.text_id", "report_passages.number"]
        ),
        sa.ForeignKeyConstraint(
            ["announcement_id", "announced"],
            ["announcement_passages.announcement_id", "announcement_passages.number"],
        ),
        sa.CheckConstraint(
            "num_nonnulls(text_id, announcement_id, figure_id) = 1"
            " AND (text_id IS NULL) = (passage IS NULL)"
            " AND (announcement_id IS NULL) = (announced IS NULL)"
            " AND (figure_id IS NULL) = (url IS NOT NULL)",
            name="ask_sources_one",
        ),
    )


def downgrade() -> None:
    op.drop_table("ask_sources")
    op.drop_table("ask_sentences")
    op.drop_index("ask_questions_asked", "ask_questions")
    op.drop_table("ask_questions")

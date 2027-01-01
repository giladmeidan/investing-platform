"""The daily note, and a step for it in the daily runs. It only adds: the rules about steps are
replaced by ones that allow more."""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"  # 0014 belongs to T014, which is not merged yet

STEPS = "'dollar', 'reports', 'prices', 'news', 'file', 'announcements', 'indexes'"
OF_ALL = "'dollar', 'indexes'"


def moment(name: str, null: bool = False) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=null)


def words(name: str, null: bool = False) -> sa.Column[str]:
    return sa.Column(name, sa.Text, nullable=null)


def upgrade() -> None:
    op.create_table(
        "daily_notes",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("day", sa.Date, nullable=False, unique=True),
        sa.Column("since", sa.Date, nullable=False),
        moment("made_at"),
        sa.Column("unread", sa.ARRAY(sa.Text), nullable=False),
        words("state"),
        words("problem", null=True),
        sa.Column("run_id", sa.Text, nullable=False, unique=True),
        sa.Column("withheld", sa.Integer, nullable=False),
        sa.Column("left_out", sa.Integer, nullable=False),
        sa.Column("cut", sa.Boolean, nullable=False),
        sa.Column("prompts", sa.Integer),
        words("answered_by", null=True),
        words("writer", null=True),
        words("checker", null=True),
        sa.CheckConstraint("since < day", name="daily_notes_since"),
        sa.CheckConstraint(
            "state IN ('quiet', 'writing', 'written', 'failed')", name="daily_notes_state"
        ),
        sa.CheckConstraint(
            "(state = 'failed') = (problem IS NOT NULL)", name="daily_notes_problem"
        ),
    )
    op.create_table(
        "note_lines",
        sa.Column("note_id", sa.Integer, sa.ForeignKey("daily_notes.id"), primary_key=True),
        sa.Column("position", sa.Integer, primary_key=True),
        words("kind"),
        words("symbol"),
        sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id")),
        words("state"),
        words("currency", null=True),
        sa.Column("value", sa.Numeric),
        sa.Column("day", sa.Date),
        sa.Column("base_value", sa.Numeric),
        sa.Column("base_day", sa.Date),
        words("source", null=True),
        moment("read_at", null=True),
        sa.CheckConstraint("kind IN ('index', 'dollar', 'share')", name="note_lines_kind"),
        sa.CheckConstraint(
            "(kind = 'share') = (company_id IS NOT NULL)", name="note_lines_company"
        ),
        sa.CheckConstraint("state IN ('new', 'same', 'missing')", name="note_lines_state"),
        sa.CheckConstraint(
            "num_nonnulls(value, day, source, read_at)"
            " = CASE state WHEN 'missing' THEN 0 ELSE 4 END",
            name="note_lines_value",
        ),
        sa.CheckConstraint(
            "(base_value IS NULL) = (base_day IS NULL) AND (base_day IS NULL OR state = 'new')",
            name="note_lines_base",
        ),
    )
    op.create_table(
        "note_events",
        sa.Column("note_id", sa.Integer, sa.ForeignKey("daily_notes.id"), primary_key=True),
        sa.Column("position", sa.Integer, primary_key=True),
        sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=False),
        sa.Column("announcement_id", sa.Integer, sa.ForeignKey("announcements.id"), unique=True),
        sa.Column("report_id", sa.Integer, sa.ForeignKey("reports.id"), unique=True),
        sa.CheckConstraint("num_nonnulls(announcement_id, report_id) = 1", name="note_events_one"),
    )
    op.create_table(
        "note_sentences",
        sa.Column("note_id", sa.Integer, sa.ForeignKey("daily_notes.id"), primary_key=True),
        sa.Column("position", sa.Integer, primary_key=True),
        sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=False),
        words("text"),
        sa.Column("quotes", sa.ARRAY(sa.Text), nullable=False),
        words("finding", null=True),
        words("why"),
        sa.CheckConstraint(
            "finding IN ('partly', 'not_supported', 'advice', 'no_quote', 'no_answer', 'by_code')",
            name="note_sentences_finding",
        ),
    )
    op.create_table(
        "note_sources",
        sa.Column("note_id", sa.Integer, primary_key=True),
        sa.Column("sentence", sa.Integer, primary_key=True),
        sa.Column("position", sa.Integer, primary_key=True),
        sa.Column("announcement_id", sa.Integer),
        sa.Column("passage", sa.Integer),
        sa.Column("figure_id", sa.Integer, sa.ForeignKey("figures.id")),
        words("url", null=True),
        sa.ForeignKeyConstraint(
            ["note_id", "sentence"], ["note_sentences.note_id", "note_sentences.position"]
        ),
        sa.ForeignKeyConstraint(
            ["announcement_id", "passage"],
            ["announcement_passages.announcement_id", "announcement_passages.number"],
        ),
        sa.CheckConstraint(
            "num_nonnulls(announcement_id, figure_id) = 1"
            " AND (announcement_id IS NULL) = (passage IS NULL)"
            " AND (announcement_id IS NULL) = (url IS NULL)",
            name="note_sources_one",
        ),
    )
    op.add_column("floor_steps", sa.Column("note_id", sa.Integer, sa.ForeignKey("daily_notes.id")))
    allow(f"{STEPS}, 'note'", f"{OF_ALL}, 'note'")


def downgrade() -> None:
    allow(STEPS, OF_ALL)
    op.drop_column("floor_steps", "note_id")
    for table in ("note_sources", "note_sentences", "note_events", "note_lines", "daily_notes"):
        op.drop_table(table)


def allow(steps: str, of_all: str) -> None:
    op.drop_constraint("floor_steps_what", "floor_steps")
    op.create_check_constraint("floor_steps_what", "floor_steps", f"what IN ({steps})")
    op.drop_constraint("floor_steps_company", "floor_steps")
    op.create_check_constraint(
        "floor_steps_company", "floor_steps", f"(what IN ({of_all})) = (company_id IS NULL)"
    )

"""Ideas with both sides. It only adds.

What is logged stays as it was: the database refuses to change or delete it, and refuses to add a
sentence, a source or a test to an idea that was stored before.
"""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"

LOGGED = ("ideas", "idea_sentences", "idea_sources", "idea_tests")


def number(
    name: str, *more: sa.ForeignKey, key: bool = False, null: bool = False
) -> sa.Column[int]:
    return sa.Column(name, sa.Integer, *more, primary_key=key, nullable=null)


def words(name: str, null: bool = False) -> sa.Column[str]:
    return sa.Column(name, sa.Text, nullable=null)


def many(name: str) -> sa.Column[list[str]]:
    return sa.Column(name, sa.ARRAY(sa.Text), nullable=False)


def day(name: str, null: bool = False) -> sa.Column[object]:
    return sa.Column(name, sa.Date, nullable=null)


def moment(name: str, null: bool = False) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=null)


def upgrade() -> None:
    op.create_table(
        "idea_runs",
        sa.Column("id", sa.Text, primary_key=True),
        number("company_id", sa.ForeignKey("companies.id")),
        number("prompts"),
        words("made_from"),
        words("state"),
        words("problem", null=True),
        words("doing", null=True),
        number("steps_done"),
        number("steps", null=True),
        moment("started_at"),
        moment("ended_at", null=True),
        sa.CheckConstraint("state IN ('running', 'done', 'failed')", name="idea_runs_state"),
        sa.CheckConstraint("(state = 'failed') = (problem IS NOT NULL)", name="idea_runs_problem"),
        sa.CheckConstraint(
            "doing IN ('reading', 'writing', 'challenging', 'judging', 'revising', 'checking')",
            name="idea_runs_doing",
        ),
    )
    op.create_index("idea_runs_company", "idea_runs", ["company_id", "started_at"])
    op.create_table(
        "ideas",
        number("id", key=True),
        number("company_id", sa.ForeignKey("companies.id")),
        sa.Column("run_id", sa.Text, sa.ForeignKey("idea_runs.id"), nullable=False, unique=True),
        moment("made_at"),
        words("outcome"),
        words("frame", null=True),
        day("ends_on", null=True),
        day("event_on", null=True),
        sa.Column("revised", sa.Boolean, nullable=False),
        sa.Column("price", sa.Numeric, nullable=False),
        day("price_day"),
        words("price_currency"),
        words("price_source"),
        number("file_id", sa.ForeignKey("company_files.id")),
        many("published"),
        many("unseen"),
        number("left_out"),
        number("withheld"),
        number("prompts"),
        words("answered_by"),
        words("reader"),
        words("analyst"),
        words("challenger"),
        words("checker"),
        sa.CheckConstraint(
            "outcome IN ('stands', 'doubts', 'rejected', 'none')", name="ideas_outcome"
        ),
        sa.CheckConstraint("frame IN ('short', 'long')", name="ideas_frame"),
        sa.CheckConstraint("(outcome = 'none') = (frame IS NULL)", name="ideas_none"),
        sa.CheckConstraint("price > 0", name="ideas_price"),
    )
    op.create_index("ideas_company", "ideas", ["company_id", "id"])
    op.create_table(
        "idea_sentences",
        number("idea_id", sa.ForeignKey("ideas.id"), key=True),
        number("position", key=True),
        words("part"),
        number("point"),
        words("kind"),
        words("text"),
        words("holds", null=True),
        words("finding", null=True),
        words("why"),
        many("quotes"),
        sa.CheckConstraint(
            "part IN ('reason', 'title', 'event', 'case', 'movers', 'watch', 'against',"
            " 'answers', 'verdict')",
            name="idea_sentences_part",
        ),
        sa.CheckConstraint("kind IN ('fact', 'statement', 'view')", name="idea_sentences_kind"),
        sa.CheckConstraint("holds IN ('holds', 'weak', 'fails')", name="idea_sentences_holds"),
    )
    op.create_table(
        "idea_sources",
        number("idea_id", key=True),
        number("sentence", key=True),
        number("position", key=True),
        number("text_id", null=True),
        number("passage", null=True),
        number("announcement_id", null=True),
        number("announcement_passage", null=True),
        number("figure_id", sa.ForeignKey("figures.id"), null=True),
        sa.ForeignKeyConstraint(
            ["idea_id", "sentence"], ["idea_sentences.idea_id", "idea_sentences.position"]
        ),
        sa.ForeignKeyConstraint(
            ["text_id", "passage"], ["report_passages.text_id", "report_passages.number"]
        ),
        sa.ForeignKeyConstraint(
            ["announcement_id", "announcement_passage"],
            ["announcement_passages.announcement_id", "announcement_passages.number"],
        ),
        sa.CheckConstraint(
            "num_nonnulls(text_id, announcement_id, figure_id) = 1"
            " AND (text_id IS NULL) = (passage IS NULL)"
            " AND (announcement_id IS NULL) = (announcement_passage IS NULL)",
            name="idea_sources_one",
        ),
    )
    op.create_table(
        "idea_tests",
        number("idea_id", sa.ForeignKey("ideas.id"), key=True),
        number("position", key=True),
        words("measure"),
        words("span"),
        words("way"),
        sa.Column("value", sa.Numeric, nullable=False),
        words("currency", null=True),
        sa.Column("from_value", sa.Numeric, nullable=False),
        words("from_label"),
        day("by"),
        sa.CheckConstraint(
            "measure IN ('closing_price', 'sales', 'operating_profit', 'net_profit',"
            " 'operating_cash_flow', 'sales_growth', 'operating_margin')",
            name="idea_tests_measure",
        ),
        sa.CheckConstraint("span IN ('day', 'year', 'quarter')", name="idea_tests_span"),
        sa.CheckConstraint("way = 'below'", name="idea_tests_way"),
    )
    op.execute(
        "CREATE FUNCTION idea_is_logged() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN"
        " RAISE EXCEPTION 'a logged idea never changes (%)', TG_TABLE_NAME; END $$"
    )
    # A row made in this transaction has its number as xmin. Any other one was logged before.
    op.execute(
        "CREATE FUNCTION idea_is_new() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN"
        " IF NOT EXISTS (SELECT FROM ideas WHERE id = NEW.idea_id"
        " AND xmin = pg_current_xact_id()::xid)"
        " THEN RAISE EXCEPTION 'nothing is added to a logged idea (%)', TG_TABLE_NAME; END IF;"
        " RETURN NEW; END $$"
    )
    for table in LOGGED:
        op.execute(
            f"CREATE TRIGGER logged BEFORE UPDATE OR DELETE OR TRUNCATE ON {table}"
            " FOR EACH STATEMENT EXECUTE FUNCTION idea_is_logged()"
        )
        if table != "ideas":
            op.execute(
                f"CREATE TRIGGER only_new BEFORE INSERT ON {table}"
                " FOR EACH ROW EXECUTE FUNCTION idea_is_new()"
            )


def downgrade() -> None:
    for table in reversed(LOGGED):
        op.drop_table(table)
    op.drop_table("idea_runs")
    op.execute("DROP FUNCTION idea_is_new")
    op.execute("DROP FUNCTION idea_is_logged")

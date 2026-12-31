"""How ideas end and what the owner thinks of them, and a step for it in the daily runs. It only
adds: the rules about steps are replaced by ones that allow more.

As with the ideas themselves, the database refuses to change or delete these rows.
"""

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0014"

KEPT = ("idea_ends", "idea_results", "idea_checks", "idea_feedback")
STEPS = "'dollar', 'reports', 'prices', 'news', 'file', 'announcements', 'indexes'"
OF_ALL = "'dollar', 'indexes'"


def moment(name: str) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False)


def words(name: str, null: bool = False) -> sa.Column[str]:
    return sa.Column(name, sa.Text, nullable=null)


def amount(name: str, null: bool = False) -> sa.Column[object]:
    return sa.Column(name, sa.Numeric, nullable=null)


def day(name: str) -> sa.Column[object]:
    return sa.Column(name, sa.Date, nullable=False)


def idea(key: bool = False) -> sa.Column[int]:
    return sa.Column(
        "idea_id", sa.Integer, sa.ForeignKey("ideas.id"), primary_key=key, nullable=False
    )


def upgrade() -> None:
    op.create_table(
        "idea_ends",
        idea(key=True),
        words("how"),
        day("day"),
        moment("found_at"),
        sa.Column("test", sa.Integer),
        amount("value", null=True),
        words("currency", null=True),
        words("label", null=True),
        words("source", null=True),
        words("url", null=True),
        amount("times", null=True),
        sa.Column("tests", sa.ARRAY(sa.Text), nullable=False),
        words("reason", null=True),
        sa.CheckConstraint(
            "how IN ('wrong_if', 'time_up', 'you_saw', 'you')", name="idea_ends_how"
        ),
        sa.CheckConstraint("(how = 'wrong_if') = (test IS NOT NULL)", name="idea_ends_test"),
        sa.CheckConstraint("(how = 'you') = (reason IS NOT NULL)", name="idea_ends_reason"),
        sa.CheckConstraint(
            "(how IN ('wrong_if', 'time_up')) = (value IS NOT NULL)"
            " AND (value IS NULL) = (label IS NULL) AND (value IS NULL) = (source IS NULL)",
            name="idea_ends_value",
        ),
        sa.ForeignKeyConstraint(["idea_id", "test"], ["idea_tests.idea_id", "idea_tests.position"]),
    )
    op.create_table(
        "idea_results",
        sa.Column("idea_id", sa.Integer, sa.ForeignKey("idea_ends.idea_id"), primary_key=True),
        moment("made_at"),
        day("day"),
        amount("close"),
        amount("times"),
        words("index_name"),
        amount("index_from"),
        day("index_from_day"),
        amount("index_to"),
        day("index_to_day"),
        sa.CheckConstraint("close > 0 AND times > 0", name="idea_results_close"),
        sa.CheckConstraint("index_from > 0 AND index_to > 0", name="idea_results_index"),
    )
    op.create_table(
        "idea_checks",
        sa.Column("id", sa.Integer, primary_key=True),
        idea(),
        moment("made_at"),
        sa.Column("happened", sa.Boolean, nullable=False),
    )
    op.create_table(
        "idea_feedback",
        sa.Column("id", sa.Integer, primary_key=True),
        idea(),
        moment("made_at"),
        words("opinion"),
        words("reason", null=True),
        words("note"),
        sa.CheckConstraint(
            "opinion IN ('useful', 'not_useful', 'knew_it')", name="idea_feedback_opinion"
        ),
        sa.CheckConstraint(
            "reason IN ('new_to_me', 'both_sides', 'good_timing', 'weak_case', 'too_risky',"
            " 'wrong_time_frame', 'not_my_kind')",
            name="idea_feedback_reason",
        ),
    )
    op.create_index("idea_checks_idea", "idea_checks", ["idea_id", "id"])
    op.create_index("idea_feedback_idea", "idea_feedback", ["idea_id", "id"])
    for table in KEPT:
        op.execute(
            f"CREATE TRIGGER logged BEFORE UPDATE OR DELETE OR TRUNCATE ON {table}"
            " FOR EACH STATEMENT EXECUTE FUNCTION idea_is_logged()"
        )
    allow(f"{STEPS}, 'record'", f"{OF_ALL}, 'record'")


def downgrade() -> None:
    allow(STEPS, OF_ALL)
    for table in ("idea_feedback", "idea_checks", "idea_results", "idea_ends"):
        op.drop_table(table)


def allow(steps: str, of_all: str) -> None:
    op.drop_constraint("floor_steps_what", "floor_steps")
    op.create_check_constraint("floor_steps_what", "floor_steps", f"what IN ({steps})")
    op.drop_constraint("floor_steps_company", "floor_steps")
    op.create_check_constraint(
        "floor_steps_company", "floor_steps", f"(what IN ({of_all})) = (company_id IS NULL)"
    )

"""The floor's own looks for ideas, and two steps for them in the daily runs. It only adds: the
rules about steps are replaced by ones that allow more."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0018"
down_revision = "0017"

STEPS = "'dollar', 'reports', 'prices', 'news', 'file', 'announcements', 'indexes', 'record'"
OF_ALL = "'dollar', 'indexes', 'record'"


def words(name: str, null: bool = False) -> sa.Column[str]:
    return sa.Column(name, sa.Text, nullable=null)


def number(name: str, null: bool = False) -> sa.Column[int]:
    return sa.Column(name, sa.Integer, nullable=null)


def moment(name: str) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False)


def upgrade() -> None:
    op.create_table(
        "scout_looks",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("week", sa.Date, nullable=False),
        words("kind"),
        moment("since"),
        moment("made_at"),
        words("outcome"),
        sa.Column("run_id", sa.Text, unique=True),
        number("refused"),
        number("prompts", null=True),
        words("answered_by", null=True),
        words("scout", null=True),
        words("checker", null=True),
        sa.CheckConstraint("kind IN ('weekly', 'between')", name="scout_looks_kind"),
        sa.CheckConstraint(
            "outcome IN ('quiet', 'unread', 'nobody', 'none', 'chosen')", name="scout_looks_outcome"
        ),
        sa.CheckConstraint(
            "(outcome IN ('quiet', 'unread', 'nobody')) = (run_id IS NULL)",
            name="scout_looks_asked",
        ),
        sa.CheckConstraint("extract(isodow FROM week) = 6", name="scout_looks_week"),
    )
    op.create_index("scout_looks_of_week", "scout_looks", ["week"])
    op.create_table(
        "scout_companies",
        sa.Column("look_id", sa.Integer, sa.ForeignKey("scout_looks.id"), primary_key=True),
        sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), primary_key=True),
        number("position"),
        words("state"),
        sa.Column("facts", JSONB, nullable=False),
        number("rank", null=True),
        sa.Column("named", sa.ARRAY(sa.Text), nullable=False),
        words("why"),
        sa.CheckConstraint(
            "state IN ('nothing_new', 'open_idea', 'not_now', 'limited', 'passed_over', 'chosen')",
            name="scout_companies_state",
        ),
        sa.CheckConstraint("(state = 'chosen') = (rank IS NOT NULL)", name="scout_companies_rank"),
        sa.CheckConstraint(
            "state <> 'chosen' OR cardinality(named) > 0", name="scout_companies_named"
        ),
    )
    op.add_column("floor_steps", sa.Column("ai_run_id", sa.Text))
    allow(f"{STEPS}, 'scout', 'idea'", f"{OF_ALL}, 'scout'")


def downgrade() -> None:
    allow(STEPS, OF_ALL)
    op.drop_column("floor_steps", "ai_run_id")
    op.drop_table("scout_companies")
    op.drop_table("scout_looks")


def allow(steps: str, of_all: str) -> None:
    op.drop_constraint("floor_steps_what", "floor_steps")
    op.create_check_constraint("floor_steps_what", "floor_steps", f"what IN ({steps})")
    op.drop_constraint("floor_steps_company", "floor_steps")
    op.create_check_constraint(
        "floor_steps_company", "floor_steps", f"(what IN ({of_all})) = (company_id IS NULL)"
    )

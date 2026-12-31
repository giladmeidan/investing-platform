"""The runs of the floor, their steps, and the switch for the automatic ones. It only adds."""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"


def moment(name: str, null: bool = True) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=null)


def upgrade() -> None:
    op.create_table(
        "floor_runs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("kind", sa.Text, nullable=False),
        moment("due_at"),
        sa.Column("missed", sa.Integer, nullable=False),
        moment("made_at", null=False),
        moment("started_at"),
        moment("ended_at"),
        sa.Column("why", sa.Text),
        sa.CheckConstraint("kind IN ('daily', 'files')", name="floor_runs_kind"),
        sa.CheckConstraint("(kind = 'daily') = (due_at IS NOT NULL)", name="floor_runs_due"),
        sa.CheckConstraint("why IN ('switched_off', 'overtaken')", name="floor_runs_why"),
        sa.CheckConstraint("why IS NULL OR ended_at IS NOT NULL", name="floor_runs_ended"),
    )
    op.create_index("floor_runs_one_a_day", "floor_runs", ["due_at"], unique=True)
    op.create_index(
        "floor_runs_one_open",
        "floor_runs",
        ["kind"],
        unique=True,
        postgresql_where=sa.text("ended_at IS NULL"),
    )
    op.create_table(
        "floor_steps",
        sa.Column("run_id", sa.Integer, sa.ForeignKey("floor_runs.id"), primary_key=True),
        sa.Column("position", sa.Integer, primary_key=True),
        sa.Column("what", sa.Text, nullable=False),
        sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id")),
        sa.Column("state", sa.Text, nullable=False),
        sa.Column("note", sa.Text),
        sa.Column("reports", sa.Text),
        sa.Column("file_run_id", sa.Text, sa.ForeignKey("file_runs.id")),
        moment("started_at"),
        moment("ended_at"),
        sa.CheckConstraint(
            "what IN ('dollar', 'reports', 'prices', 'news', 'file')", name="floor_steps_what"
        ),
        sa.CheckConstraint("(what = 'dollar') = (company_id IS NULL)", name="floor_steps_company"),
        sa.CheckConstraint(
            "state IN ('open', 'done', 'failed', 'put_off', 'dropped')", name="floor_steps_state"
        ),
        sa.CheckConstraint(
            "state IN ('open', 'dropped') OR note IS NOT NULL", name="floor_steps_note"
        ),
    )
    op.create_index("floor_steps_company_what", "floor_steps", ["company_id", "what"])
    op.create_table(
        "floor_switch",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("automatic", sa.Boolean, nullable=False),
        moment("changed_at", null=False),
        sa.CheckConstraint("id = 1", name="floor_switch_one"),
    )


def downgrade() -> None:
    op.drop_table("floor_switch")
    op.drop_table("floor_steps")
    op.drop_table("floor_runs")

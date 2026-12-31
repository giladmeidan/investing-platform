"""The text of reports: its main parts, cut into numbered passages that never change."""

from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"


def moment(name: str) -> sa.Column[datetime]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False)


def upgrade() -> None:
    op.create_table(
        "report_texts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("report_id", sa.Integer, sa.ForeignKey("reports.id"), nullable=False),
        sa.Column("rules", sa.Integer, nullable=False),
        sa.Column("characters", sa.Integer, nullable=False),
        moment("read_at"),
        sa.UniqueConstraint("report_id", "rules"),
    )
    op.create_table(
        "report_parts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("text_id", sa.Integer, sa.ForeignKey("report_texts.id"), nullable=False),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("state", sa.Text, nullable=False),
        sa.Column("heading", sa.Text, nullable=False),
        sa.Column("anchor", sa.Text, nullable=False),
        sa.CheckConstraint("name IN ('business', 'risks', 'management')", name="report_parts_name"),
        sa.CheckConstraint(
            "state IN ('found', 'elsewhere', 'not_found')", name="report_parts_state"
        ),
        sa.UniqueConstraint("text_id", "name"),
    )
    op.create_table(
        "report_passages",
        sa.Column("text_id", sa.Integer, sa.ForeignKey("report_texts.id"), primary_key=True),
        sa.Column("number", sa.Integer, primary_key=True),
        sa.Column("part_id", sa.Integer, sa.ForeignKey("report_parts.id"), nullable=False),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("anchor", sa.Text, nullable=False),
        sa.CheckConstraint("number > 0", name="report_passages_number"),
        sa.CheckConstraint("kind IN ('heading', 'text', 'table')", name="report_passages_kind"),
    )
    op.create_index("report_passages_part", "report_passages", ["part_id", "number"])
    op.create_table(
        "report_text_tries",
        sa.Column("report_id", sa.Integer, sa.ForeignKey("reports.id"), primary_key=True),
        moment("tried_at"),
        sa.Column("problem", sa.Text),
    )


def downgrade() -> None:
    op.drop_table("report_text_tries")
    op.drop_index("report_passages_part", "report_passages")
    op.drop_table("report_passages")
    op.drop_table("report_parts")
    op.drop_table("report_texts")

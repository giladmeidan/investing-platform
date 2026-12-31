"""What companies announce between their reports, and a step for it in the daily runs. It only
adds: the rule about steps is replaced by one that allows more."""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"

STEPS = "'dollar', 'reports', 'prices', 'news', 'file'"


def moment(name: str, null: bool = False) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=null)


def upgrade() -> None:
    op.create_table(
        "announcements",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=False),
        sa.Column("source", sa.Text, nullable=False),
        sa.Column("sec_id", sa.BigInteger, nullable=False),
        sa.Column("number", sa.Text, nullable=False),
        sa.Column("form", sa.Text, nullable=False),
        sa.Column("filed_on", sa.Date, nullable=False),
        sa.Column("items", sa.ARRAY(sa.Text), nullable=False),
        sa.Column("url", sa.Text, nullable=False),
        moment("listed_at"),
        moment("text_read_at", null=True),
        moment("tried_at", null=True),
        sa.Column("tries", sa.Integer, nullable=False),
        sa.Column("problem", sa.Text),
        sa.UniqueConstraint("company_id", "source", "sec_id", "number"),
    )
    op.create_table(
        "announcement_documents",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("announcement_id", sa.Integer, sa.ForeignKey("announcements.id"), nullable=False),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("description", sa.Text, nullable=False),
        sa.Column("url", sa.Text, nullable=False),
        sa.Column("why_not", sa.Text),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("pictures", sa.Integer, nullable=False),
        sa.Column("in_pictures", sa.Boolean, nullable=False),
        sa.CheckConstraint(
            "why_not IN ('format', 'large', 'no_text', 'broken')", name="announcement_documents_why"
        ),
        sa.UniqueConstraint("announcement_id", "position"),
    )
    op.create_table(
        "announcement_passages",
        sa.Column(
            "announcement_id", sa.Integer, sa.ForeignKey("announcements.id"), primary_key=True
        ),
        sa.Column("number", sa.Integer, primary_key=True),
        sa.Column(
            "document_id", sa.Integer, sa.ForeignKey("announcement_documents.id"), nullable=False
        ),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("anchor", sa.Text, nullable=False),
        sa.CheckConstraint("number > 0", name="announcement_passages_number"),
        sa.CheckConstraint(
            "kind IN ('heading', 'text', 'table')", name="announcement_passages_kind"
        ),
    )
    op.create_index(
        "announcement_passages_document", "announcement_passages", ["document_id", "number"]
    )
    op.create_table(
        "announcement_readings",
        sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), primary_key=True),
        sa.Column("sec_id", sa.BigInteger, nullable=False),
        sa.Column("since", sa.Date),
        moment("read_at", null=True),
        moment("tried_at"),
        sa.Column("problem", sa.Text),
    )
    allow(f"{STEPS}, 'announcements'")


def downgrade() -> None:
    allow(STEPS)
    op.drop_table("announcement_readings")
    op.drop_index("announcement_passages_document", "announcement_passages")
    op.drop_table("announcement_passages")
    op.drop_table("announcement_documents")
    op.drop_table("announcements")


def allow(steps: str) -> None:
    op.drop_constraint("floor_steps_what", "floor_steps")
    op.create_check_constraint("floor_steps_what", "floor_steps", f"what IN ({steps})")

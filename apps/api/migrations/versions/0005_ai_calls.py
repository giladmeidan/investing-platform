"""The ledger of the calls to AI models."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade() -> None:
    op.create_table(
        "ai_calls",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("run_id", sa.Text, nullable=False),
        sa.Column("purpose", sa.Text, nullable=False),
        sa.Column("agent", sa.Text, nullable=False),
        sa.Column("source", sa.Text, nullable=False),
        sa.Column("model", sa.Text, nullable=False),
        sa.Column("state", sa.Text, nullable=False),
        sa.Column("cost", sa.Numeric(14, 10), nullable=False),
        sa.Column("max_tokens", sa.Integer, nullable=False),
        sa.Column("input_tokens", sa.Integer),
        sa.Column("output_tokens", sa.Integer),
        sa.Column("problem", sa.Text),
        sa.Column("asked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("purpose IN ('run', 'test')", name="ai_calls_purpose"),
        sa.CheckConstraint(
            "state IN ('open', 'answered', 'failed', 'unknown', 'stopped')", name="ai_calls_state"
        ),
        sa.CheckConstraint("cost >= 0", name="ai_calls_cost"),
        sa.CheckConstraint("state <> 'stopped' OR cost = 0", name="ai_calls_stopped"),
    )
    op.create_index("ai_calls_asked_at", "ai_calls", ["asked_at"])
    op.create_index("ai_calls_run_id", "ai_calls", ["run_id"])


def downgrade() -> None:
    op.drop_table("ai_calls")

"""A sentence that code refused goes back to the analyst too, so a finding can be code's.

It only allows one more word. No row changes.
"""

from alembic import op

revision = "0009"
down_revision = "0008"

BEFORE = "finding IN ('partly', 'not_supported', 'advice', 'no_quote', 'no_answer')"
NOW = "finding IN ('partly', 'not_supported', 'advice', 'no_quote', 'no_answer', 'by_code')"


def upgrade() -> None:
    op.drop_constraint("file_findings_finding", "file_findings")
    op.create_check_constraint("file_findings_finding", "file_findings", NOW)


def downgrade() -> None:
    op.drop_constraint("file_findings_finding", "file_findings")
    op.create_check_constraint("file_findings_finding", "file_findings", BEFORE)

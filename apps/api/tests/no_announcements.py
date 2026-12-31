"""A company that announced nothing, for the tests of other things."""

from __future__ import annotations

from datetime import date

from floor.sources.announcements import Document, Filing


class NoAnnouncements:
    source = "SEC"

    def listed(self, sec_id: int, since: date) -> tuple[Filing, ...]:
        return ()

    def text(self, sec_id: int, filing: Filing) -> tuple[Document, ...]:
        raise AssertionError("there is none")

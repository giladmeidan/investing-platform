from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    ARRAY,
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from floor.core.database import Base


class Company(Base):
    __tablename__ = "companies"
    __table_args__ = (
        CheckConstraint("market IN ('US', 'IL')", name="companies_market"),
        CheckConstraint("reports IN ('domestic', 'foreign', 'none')", name="companies_reports"),
        CheckConstraint("(reports = 'none') = (sec_id IS NULL)", name="companies_sec_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    ticker: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str] = mapped_column(Text)
    market: Mapped[str] = mapped_column(Text)
    sec_id: Mapped[int | None] = mapped_column(BigInteger)
    reports: Mapped[str] = mapped_column(Text)
    position: Mapped[int]  # its place in the owner's list
    # Set when the company is taken off the list. It is hidden, never deleted.
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Report(Base):
    """An annual or quarterly report that a source told us about."""

    __tablename__ = "reports"
    __table_args__ = (UniqueConstraint("company_id", "source", "sec_id", "number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    source: Mapped[str] = mapped_column(Text)
    sec_id: Mapped[int] = mapped_column(BigInteger)  # whose reports these are, for the source
    number: Mapped[str] = mapped_column(Text)
    form: Mapped[str] = mapped_column(Text)
    filed_on: Mapped[date]
    period_end: Mapped[date | None]
    url: Mapped[str] = mapped_column(Text)
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Figure(Base):
    """One value as one report stated it. Never deleted, and its value never changes."""

    __tablename__ = "figures"
    __table_args__ = (
        CheckConstraint(
            "measure IN ('sales', 'operating_profit', 'net_profit', 'operating_cash_flow',"
            " 'profit_before_tax', 'other_income', 'profit_per_share')",
            name="figures_measure",
        ),
        CheckConstraint("span IN ('year', 'quarter', 'to_date')", name="figures_span"),
        CheckConstraint("period_start < period_end", name="figures_period"),
        UniqueConstraint(
            *("report_id", "measure", "span", "period_start", "period_end", "currency", "value")
        ),
        # The database itself refuses a second figure for the same period.
        Index(
            "figures_one_current",
            *("company_id", "measure", "span", "period_end"),
            unique=True,
            postgresql_where=text("replaced_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id"))
    measure: Mapped[str] = mapped_column(Text)
    span: Mapped[str] = mapped_column(Text)
    label: Mapped[str] = mapped_column(Text)
    period_start: Mapped[date]
    period_end: Mapped[date]
    value: Mapped[Decimal] = mapped_column(Numeric)
    currency: Mapped[str] = mapped_column(Text)
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    stated_until: Mapped[date]  # when the last report that gives this same value was filed
    # Set when a later report gave another value, or the source no longer gives this one.
    replaced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    report: Mapped[Report] = relationship(lazy="joined", innerjoin=True)


class ReportReading(Base):
    """How the last reading of a company's reports went. One row per company."""

    __tablename__ = "report_readings"
    __table_args__ = (
        CheckConstraint(
            "coverage IN ('figures', 'unsupported', 'none')", name="report_readings_coverage"
        ),
    )

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), primary_key=True)
    sec_id: Mapped[int] = mapped_column(BigInteger)  # another number on the list: a new start
    company_name: Mapped[str | None] = mapped_column(Text)  # as the source calls it
    coverage: Mapped[str | None] = mapped_column(Text)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # last success
    tried_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    problem: Mapped[str | None] = mapped_column(Text)  # of the last try; empty when it worked


class PriceSeries(Base):
    """The prices of one share, of the dollar or of an index, and how their last reading went."""

    __tablename__ = "price_series"
    __table_args__ = (CheckConstraint("currency IN ('USD', 'ILS')", name="price_series_currency"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(Text, unique=True)  # a ticker, DOLLAR or an INDEX
    # All empty until a first reading works.
    source: Mapped[str | None] = mapped_column(Text)
    name: Mapped[str | None] = mapped_column(Text)  # as the source calls it
    currency: Mapped[str | None] = mapped_column(Text)
    cut: Mapped[bool]  # the source's older prices are in another unit, and left out
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # last success
    # Of the last reading that stored its splits. Another time than `read_at`: they are not known.
    splits_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tried_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    problem: Mapped[str | None] = mapped_column(Text)  # of the last try; empty when it worked
    # When the source first gave an answer that does not fit the prices we have, why it does not,
    # and its last price, to know the same answer again.
    doubted_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    doubt: Mapped[str | None] = mapped_column(Text)
    doubted_day: Mapped[date | None]
    doubted_value: Mapped[Decimal | None] = mapped_column(Numeric)


class Price(Base):
    """The last price of one day, adjusted for splits up to its reading.

    Only the prices of the series' last good reading are shown: one from an earlier reading may
    be from before a split. They stay stored, with the older `read_at`.
    """

    __tablename__ = "prices"
    __table_args__ = (
        CheckConstraint("value > 0", name="prices_value"),
        CheckConstraint("currency IN ('USD', 'ILS')", name="prices_currency"),
    )

    series_id: Mapped[int] = mapped_column(ForeignKey("price_series.id"), primary_key=True)
    day: Mapped[date] = mapped_column(primary_key=True)
    value: Mapped[Decimal] = mapped_column(Numeric)
    currency: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PriceSplit(Base):
    """A split that is worked into the prices before it. As with prices, only those of the last
    good reading count."""

    __tablename__ = "price_splits"
    __table_args__ = (
        CheckConstraint("new_shares > 0 AND old_shares > 0", name="price_splits_shares"),
    )

    series_id: Mapped[int] = mapped_column(ForeignKey("price_series.id"), primary_key=True)
    day: Mapped[date] = mapped_column(primary_key=True)
    new_shares: Mapped[Decimal] = mapped_column(Numeric)  # so many for the old ones
    old_shares: Mapped[Decimal] = mapped_column(Numeric)
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class NewsStory(Base):
    """What a source said was written about a company: never the article's text."""

    __tablename__ = "news"
    __table_args__ = (
        # The database itself refuses anything but a web link without a user name.
        CheckConstraint(
            "url ~* '^https?://[^/?#@:][^/?#@]*([/?#]|$)' AND url !~ '[[:space:][:cntrl:]\\\\]'",
            name="news_url",
        ),
        UniqueConstraint("company_id", "url"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    source: Mapped[str] = mapped_column(Text)
    headline: Mapped[str] = mapped_column(Text)
    publisher: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # last time it was given


class NewsReading(Base):
    """How the last reading of a company's news went. One row per company."""

    __tablename__ = "news_readings"

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), primary_key=True)
    source: Mapped[str | None] = mapped_column(Text)  # of the last good reading
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # last success
    tried_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    problem: Mapped[str | None] = mapped_column(Text)  # of the last try; empty when it worked


class ReportText(Base):
    """The text of one report, as one edition of our reading rules cut it. Never changed and
    never deleted, so that a number in it always means the same passage."""

    __tablename__ = "report_texts"
    __table_args__ = (UniqueConstraint("report_id", "rules"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id"))
    rules: Mapped[int]
    characters: Mapped[int]  # of the whole report
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    report: Mapped[Report] = relationship(lazy="joined", innerjoin=True)


class ReportCover(Base):
    """What the first page of a report says about the company's shares."""

    __tablename__ = "report_covers"

    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id"), primary_key=True)
    shares: Mapped[Decimal | None] = mapped_column(Numeric)  # of all kinds; empty: not marked
    depositary: Mapped[bool]  # its text speaks of shares that stand for the company's own
    rules: Mapped[int]  # the edition of our reading rules
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    report: Mapped[Report] = relationship(lazy="joined", innerjoin=True)
    securities: Mapped[list[ReportSecurity]] = relationship(
        order_by="ReportSecurity.position", lazy="selectin"
    )


class ReportSecurity(Base):
    """One of its shares, or something else of it on an exchange, in the report's words."""

    __tablename__ = "report_securities"

    report_id: Mapped[int] = mapped_column(ForeignKey("report_covers.report_id"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)


class ReportPart(Base):
    """Business, risks or management's view: found, only a reference, or not found."""

    __tablename__ = "report_parts"
    __table_args__ = (
        CheckConstraint("name IN ('business', 'risks', 'management')", name="report_parts_name"),
        CheckConstraint("state IN ('found', 'elsewhere', 'not_found')", name="report_parts_state"),
        UniqueConstraint("text_id", "name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    text_id: Mapped[int] = mapped_column(ForeignKey("report_texts.id"))
    name: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    heading: Mapped[str] = mapped_column(Text)  # as the report has it
    anchor: Mapped[str] = mapped_column(Text)


class ReportPassage(Base):
    """A heading, a paragraph or a table of a part."""

    __tablename__ = "report_passages"
    __table_args__ = (
        CheckConstraint("number > 0", name="report_passages_number"),
        CheckConstraint("kind IN ('heading', 'text', 'table')", name="report_passages_kind"),
        Index("report_passages_part", "part_id", "number"),
    )

    text_id: Mapped[int] = mapped_column(ForeignKey("report_texts.id"), primary_key=True)
    number: Mapped[int] = mapped_column(primary_key=True)
    part_id: Mapped[int] = mapped_column(ForeignKey("report_parts.id"))
    kind: Mapped[str] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    anchor: Mapped[str] = mapped_column(Text)  # the nearest named place in the report's page


class ReportTextTry(Base):
    """How the last reading of one report's text went."""

    __tablename__ = "report_text_tries"

    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id"), primary_key=True)
    tried_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    problem: Mapped[str | None] = mapped_column(Text)  # empty when it worked


class Announcement(Base):
    """One filing between the reports (forms 8-K and 6-K). What the source said about it, and its
    text once that was read, never change and are never deleted."""

    __tablename__ = "announcements"
    __table_args__ = (UniqueConstraint("company_id", "source", "sec_id", "number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    source: Mapped[str] = mapped_column(Text)
    sec_id: Mapped[int] = mapped_column(BigInteger)
    number: Mapped[str] = mapped_column(Text)
    form: Mapped[str] = mapped_column(Text)
    filed_on: Mapped[date]
    items: Mapped[list[str]] = mapped_column(ARRAY(Text))  # such as 2.02; none: not stated
    url: Mapped[str] = mapped_column(Text)  # its main page
    listed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    text_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Of the last try to read the text. `tries`: on so many days the answer was of no use.
    tried_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tries: Mapped[int]
    problem: Mapped[str | None] = mapped_column(Text)  # empty when it worked

    documents: Mapped[list[AnnouncementDocument]] = relationship(
        order_by="AnnouncementDocument.position", lazy="selectin"
    )


class AnnouncementDocument(Base):
    """The main page of an announcement, or a press release beside it."""

    __tablename__ = "announcement_documents"
    __table_args__ = (
        CheckConstraint(
            "why_not IN ('format', 'large', 'no_text', 'broken')", name="announcement_documents_why"
        ),
        UniqueConstraint("announcement_id", "position"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    announcement_id: Mapped[int] = mapped_column(ForeignKey("announcements.id"))
    position: Mapped[int]
    kind: Mapped[str] = mapped_column(Text)  # as the source calls it: 8-K, EX-99.1
    description: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text)
    why_not: Mapped[str | None] = mapped_column(Text)  # why its text is not here; empty: it is
    title: Mapped[str] = mapped_column(Text)
    pictures: Mapped[int]  # on the page, and not read
    in_pictures: Mapped[bool]  # most of its words are, so only the lesser part was read


class AnnouncementPassage(Base):
    """A heading, a paragraph or a table, numbered through the whole announcement."""

    __tablename__ = "announcement_passages"
    __table_args__ = (
        CheckConstraint("number > 0", name="announcement_passages_number"),
        CheckConstraint("kind IN ('heading', 'text', 'table')", name="announcement_passages_kind"),
        Index("announcement_passages_document", "document_id", "number"),
    )

    announcement_id: Mapped[int] = mapped_column(ForeignKey("announcements.id"), primary_key=True)
    number: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("announcement_documents.id"))
    kind: Mapped[str] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    anchor: Mapped[str] = mapped_column(Text)


class AnnouncementReading(Base):
    """How the last reading of a company's announcements went. One row per company."""

    __tablename__ = "announcement_readings"

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), primary_key=True)
    sec_id: Mapped[int] = mapped_column(BigInteger)
    since: Mapped[date | None]  # older ones were never asked for; empty: no list was read yet
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # the list, last
    tried_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    problem: Mapped[str | None] = mapped_column(Text)  # what ended the last reading early

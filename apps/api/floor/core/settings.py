"""Every setting of the API, with its default. compose.yaml passes them in."""

from __future__ import annotations

from decimal import Decimal
from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings

DEFAULT_COMPANIES_FILE = "config/companies.local.yaml"
EXAMPLE_COMPANIES_FILE = "config/companies.example.yaml"


class Settings(BaseSettings):
    # The password protects nothing: the database listens on this computer only.
    database_url: str = "postgresql+psycopg://floor:floor@127.0.0.1:55433/floor"
    database_connect_seconds: int = 3
    companies_file: str = DEFAULT_COMPANIES_FILE
    # Host names a request may come in under, with commas. Others are refused (ADR-005).
    allowed_hosts: str = "localhost,127.0.0.1"
    log_level: str = "INFO"

    # The SEC asks who is reading. Only ever sent to the SEC: never logged, never shown.
    sec_contact: str = Field(default="", repr=False)
    sec_url: str = "https://data.sec.gov"
    sec_requests_per_second: float = Field(default=4, gt=0, le=8)  # the SEC's limit is 10
    # For one request; a reading is two. One that stops half-way can take twice as long.
    sec_timeout_seconds: float = 20
    sec_max_bytes: int = 100_000_000
    # Where the reports themselves are, and the most that the page of one may hold.
    sec_archive_url: str = "https://www.sec.gov"
    sec_report_max_bytes: int = Field(default=60_000_000, gt=0)
    sec_report_read_seconds: float = Field(default=60, gt=0)  # to find the parts of one report
    # Announcements of so many days are read at first, and shown.
    announcement_days: int = Field(default=365, gt=0, le=365)  # the SEC's list holds a year
    # A larger page is listed, not read. A smaller text is the label of a page of pictures.
    announcement_max_bytes: int = Field(default=10_000_000, gt=0)
    announcement_least_characters: int = Field(default=200, ge=1)
    # One reading of a company takes about so long at most. The next one goes on from there.
    announcement_seconds: float = Field(default=45, ge=0)
    # An announcement that cannot be used is asked for on so many days, then no more.
    announcement_tries: int = Field(default=3, gt=0)
    # But when the source refused or did not answer, it is asked for once more after so many days.
    announcement_again_days: int = Field(default=7, gt=0)
    # A folder with sample answers to read instead of the SEC. For tests only.
    sec_samples: str = ""

    # Yahoo gives no limit, so this is only our own good manners.
    prices_url: str = "https://query1.finance.yahoo.com"
    prices_requests_per_second: float = Field(default=2, gt=0, le=4)
    prices_timeout_seconds: float = 20
    prices_max_bytes: int = 10_000_000
    # Prices of so many days are read, six years. The page needs the ends of the last five
    # financial years, and the report about the newest one can come many months after it.
    prices_days: int = Field(default=2200, ge=2200, le=3650)
    # Made-up prices instead of Yahoo's. For tests only, and the page says so.
    prices_invented: bool = False
    # A day's price counts this long after the market closes. Before that it still moves.
    price_settles_minutes: int = 30
    # The rate of a day is in the answer's next day, once Yahoo has rewritten that one. It had
    # done so 18 hours after that next day was over; whether it does sooner is not known.
    rate_settles_hours: int = 18
    # A sudden change of this many times is a change of unit (shekels and agorot), not a price.
    price_break_times: int = Field(default=50, gt=1)
    # The newest unit is believed after this many days of prices in it.
    price_break_days: int = 5
    # Prices around a split that differ by about its size: the split was not worked in. Smaller
    # splits than the first number cannot be told from a bad day; the second is what "about" is.
    price_clear_split: float = Field(default=1.5, gt=1)
    price_split_close: float = Field(default=1.15, gt=1)
    # An answer with less than this part of the prices we have is a broken one.
    price_least_part: float = Field(default=0.5, ge=0, le=1)
    # An answer that does not fit what we have is refused for this many days, then believed.
    price_doubt_days: int = Field(default=7, ge=0)
    # A price is old when it is from before the last so many weekdays.
    price_old_weekdays: int = Field(default=3, gt=0)
    # Without a price or a rate for this many days, the one before is no longer used in its place.
    price_gap_days: int = Field(default=14, gt=0)

    # Yahoo's feed gives the newest 20 stories or so, and no limit on asking.
    news_url: str = "https://feeds.finance.yahoo.com"
    news_requests_per_second: float = Field(default=2, gt=0, le=4)
    news_timeout_seconds: float = 20
    news_max_bytes: int = 5_000_000
    # Made-up news instead of Yahoo's. For tests only, and the page says so.
    news_invented: bool = False
    # The page shows the stories of so many days, and at most so many of them.
    news_days: int = Field(default=90, gt=0)
    news_shown: int = Field(default=20, gt=0)
    # One headline twice within so many days is one story.
    news_double_days: int = Field(default=3, ge=0)
    # Longer text is cut. A longer link is left out, because a cut one leads elsewhere.
    news_headline_chars: int = Field(default=300, gt=1)
    news_publisher_chars: int = Field(default=100, gt=1)
    news_url_bytes: int = Field(default=2000, gt=0, le=2500)  # the database's index takes 2700
    # A source's clock may be this far ahead. A story from later than that is left out.
    news_ahead_minutes: int = Field(default=10, ge=0)

    # Without a key AI is off, and all else works. Only ever sent to Anthropic.
    anthropic_api_key: SecretStr = SecretStr("")
    anthropic_url: str = "https://api.anthropic.com"
    ai_timeout_seconds: float = Field(default=300, gt=0)
    # A made-up model instead of Anthropic's. For tests only, and the page says so.
    ai_invented: bool = False
    # The limits, in US dollars: a month for running, a month for testing, and one run of either.
    # Changing a default here is the owner's decision (docs/process/standing-answers.md).
    ai_month_usd: Decimal = Field(default=Decimal(7), ge=0)
    ai_test_month_usd: Decimal = Field(default=Decimal(3), ge=0)
    ai_one_run_usd: Decimal = Field(default=Decimal("0.50"), ge=0)
    # Anthropic's count of a question is an estimate. This part more is set aside.
    ai_count_margin: Decimal = Field(default=Decimal("0.02"), ge=0)
    # The Floor activity screen shows the calls of so many of the last runs.
    ai_runs_shown: int = Field(default=20, gt=0)
    # A long part of a report goes to the reader in pieces of so many characters, about 40,000
    # tokens. Over 100,000 tokens a question would cost five times as much.
    file_piece_characters: int = Field(default=120_000, ge=1000, le=250_000)

    # Ideas (T014). A short one ends after so many days, a long one after so many.
    idea_short_days: int = Field(default=92, gt=0)
    idea_long_days: int = Field(default=1096, gt=0)
    # A rejected one is not looked at again for so many days, unless something new was published.
    idea_rest_days: int = Field(default=30, ge=0)
    # A sentence for which the fact checker gives no answer that can be used does not stand. With
    # more such sentences than this, in percent, nobody checked the card, and there is none.
    idea_most_unanswered: int = Field(default=20, ge=0, le=100)
    # So many of the newest announcements since the last report are read. One with more characters
    # than this is made into facts first.
    idea_announcements: int = Field(default=12, ge=0, le=21)
    idea_news_characters: int = Field(default=6_000, gt=0)
    # The analyst and the challenger read so many characters of passages, about 10,000 tokens.
    idea_characters: int = Field(default=40_000, gt=0)
    # A "wrong if" has so many days at least, and lies at most so many percent below the newest
    # value, and at most so many widths of the company's own past below that past.
    idea_test_least_days: int = Field(default=7, gt=0)
    idea_test_least_fall: int = Field(default=2, gt=0)
    idea_test_most_fall: int = Field(default=50, gt=0, le=100)
    idea_test_reach: Decimal = Field(default=Decimal("0.5"), ge=0)
    idea_price_past_days: int = Field(default=1826, gt=0)
    # A report is there so many days after its period at the latest.
    idea_report_days: int = Field(default=120, gt=0)

    # The record of ideas (T015). The source's price of the logged day may differ by this part.
    record_price_close: Decimal = Field(default=Decimal("0.005"), ge=0, lt=1)
    # With fewer ended ideas than this it is too early to judge.
    record_least_ended: int = Field(default=20, gt=0)
    # So many days before an idea's time is up, the owner is asked for what only they can check.
    record_remind_days: int = Field(default=14, ge=0)
    # The owner's note, or the reason for ending an idea, may be so long.
    record_note_characters: int = Field(default=1000, gt=0)

    # The floor's own search for ideas (T016). So many a week at most, of a week that begins on
    # Saturday. None: it does not search. More is the owner's decision (standing-answers.md).
    scout_ideas: int = Field(default=2, ge=0, le=2)
    # It stops when the month has cost so much, one more idea at its highest cost included. The
    # rest of the month's limit stays for files, notes and the owner's own questions.
    scout_month_usd: Decimal = Field(default=Decimal(5), ge=0)
    # An idea that stopped for a reason that may pass is tried on so many days.
    scout_tries: int = Field(default=2, gt=0)
    # The first look goes back so many days. What was filed so many days before a look and read
    # only after it is still new.
    scout_first_days: int = Field(default=7, gt=0)
    scout_late_days: int = Field(default=5, ge=0)
    # A price moved beyond its usual size when this part of the moves over as many days in the
    # year before were smaller. With fewer such moves to compare with, nothing is said.
    scout_usual_part: Decimal = Field(default=Decimal("0.95"), gt=0, le=1)
    scout_least_moves: int = Field(default=60, gt=0)
    # When the last full year ended longer ago than this, the years of profit say so.
    scout_old_profit_days: int = Field(default=120, gt=0)
    # From this hour on, a day's close is known in New York and in Tel Aviv.
    scout_close_hour_utc: int = Field(default=22, ge=0, le=23)
    # Of each company so many new announcements, each with so many characters of its beginning.
    scout_news: int = Field(default=5, gt=0)
    scout_characters: int = Field(default=800, ge=0)
    # The Floor activity screen shows so many of the last looks.
    scout_looks_shown: int = Field(default=5, gt=0)

    # The most that one question to the floor may cost, below the limit of any run.
    ask_one_question_usd: Decimal = Field(default=Decimal("0.15"), ge=0)
    # A question of the owner has at most so many characters, and an answer so many sentences.
    ask_question_characters: int = Field(default=500, gt=0)
    ask_sentences: int = Field(default=10, gt=0)
    # So many characters of what the search found go to the writer, shared by the companies.
    ask_characters: int = Field(default=40_000, ge=1000, le=100_000)
    # Asked for news of a company, so many of its newest announcements are read from their start,
    # then the newest with results, and older ones while there is room.
    ask_newest: int = Field(default=3, gt=0)
    # The Ask screen shows so many of the last questions.
    ask_shown: int = Field(default=20, gt=0)

    # The daily run is due at this hour, in UTC. At 4 the SEC has closed for the day, all year.
    daily_hour_utc: int = Field(default=4, ge=0, le=23)
    # Automatic runs, until the owner first uses the switch on Floor activity.
    daily_on: bool = True
    # How often the app looks whether a run is due.
    daily_check_seconds: float = Field(default=60, gt=0)
    # A source that does not answer is asked in so many rounds, with a pause between them.
    daily_rounds: int = Field(default=3, gt=0)
    daily_pause_seconds: float = Field(default=120, ge=0)
    # So many tries, one a day, to write a file for the same reports.
    daily_tries: int = Field(default=3, gt=0)
    # A daily run leaves a file alone that failed less than so many hours before it.
    daily_apart_hours: float = Field(default=6, ge=0)
    # A run waits so long for a file that the owner has written meanwhile.
    daily_wait_minutes: float = Field(default=30, ge=0)
    # The Floor activity screen shows so many of the last runs.
    daily_runs_shown: int = Field(default=14, gt=0)

    # The price against the profit. Under so much a share, the rounding of the profit alone moves
    # the result by a tenth. Over so many years of profit, the profit is next to nothing.
    profit_least: Decimal = Field(default=Decimal("0.05"), ge=Decimal("0.01"))
    profit_least_years: Decimal = Field(default=Decimal("0.5"), gt=0)
    profit_most_years: int = Field(default=200, gt=0)
    # A year that ended longer ago says nothing about today's price. A report about the year
    # after it can take 16 months.
    profit_old_days: int = Field(default=550, gt=0)
    # A report may have worked in a split that came less than so many days after it.
    split_apart_days: int = Field(default=90, gt=0)
    # With two kinds of shares: how far their number may be from the one behind the profit.
    shares_close: Decimal = Field(default=Decimal("0.1"), gt=0, lt=1)

    # Shown on a company's page. One more year is read, so that the oldest one has a growth.
    years_shown: int = 5
    quarters_shown: int = 8
    reports_shown: int = 6

    @property
    def years_read(self) -> int:
        return self.years_shown + 1

    @property
    def quarters_read(self) -> int:
        return self.quarters_shown + 4

    @property
    def host_names(self) -> frozenset[str]:
        return frozenset(name.strip().lower() for name in self.allowed_hosts.split(","))


@lru_cache
def get_settings() -> Settings:
    return Settings()

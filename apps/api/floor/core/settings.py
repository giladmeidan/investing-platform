"""Every setting of the API, with its default. compose.yaml passes them in."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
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
    # The SEC's limit is 10. A refresh in the app and `make refresh` can run at the same time,
    # so each stays below half of it.
    sec_requests_per_second: float = Field(default=4, gt=0, lt=5)
    sec_timeout_seconds: float = 20  # for one request; a reading is two
    sec_max_bytes: int = 100_000_000
    # A folder with sample answers to read instead of the SEC. For tests only.
    sec_samples: str = ""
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

"""Every setting of the API, with its default. compose.yaml passes them in."""

from __future__ import annotations

from functools import lru_cache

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

    @property
    def host_names(self) -> frozenset[str]:
        return frozenset(name.strip().lower() for name in self.allowed_hosts.split(","))


@lru_cache
def get_settings() -> Settings:
    return Settings()

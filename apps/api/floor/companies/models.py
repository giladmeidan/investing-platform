from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Text, func
from sqlalchemy.orm import Mapped, mapped_column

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

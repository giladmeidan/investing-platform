# ADR-004: Free data sources behind interfaces

Status: Accepted, news source open · 30 December 2026

## Context
Only free data is allowed. Checked on 30 December 2026 with single requests:
- The SEC's company data answered for US companies and for Israeli ones that file there. The companies tried had at least five years of annual figures.
- Companies filing as foreign issuers had **annual figures only** in that data.
- Companies name the same figure differently, and one company changes names over the years.
- Yahoo's chart address answered for US and Tel Aviv shares and for the dollar-shekel rate. Tel Aviv prices are in **agorot**, and many days in the series had no value.

## Decision
- Company figures: the SEC's public data, with its rules on request rate and on saying who is asking.
- Prices and the dollar-shekel rate: Yahoo's chart data. It is unofficial, for personal use, and can stop working.
- News: T005 compares free sources and completes this record.
- Each source has an interface, a real reader and a fake. What we read is stored with its time, so the app works when a source does not.
- No copied price series or news text in git. Test samples are invented, in the shape of the real answer. SEC samples may be real.

## Consequences
Good: no cost, and a source can be replaced in one place.
Bad: prices rest on an unofficial source. Companies listed only in Tel Aviv have no reports.

## Alternatives
- **Paid market data.** Better coverage, over the budget.
- **Reading exchange web pages.** Fragile, and the terms are unclear.

## Revisit when
Prices fail for more than two trading days, or the owner allows a paid source.

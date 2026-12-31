# ADR-004: Free data sources behind interfaces

Status: Accepted · 30 December 2026

## Context
Only free data is allowed. Checked on 30 December 2026 with single requests:
- The SEC's company data answered for US companies and for Israeli ones that file there. The companies tried had at least five years of annual figures.
- Companies filing as foreign issuers had **annual figures only** in that data.
- Companies name the same figure differently, and one company changes names over the years.
- Yahoo's chart address answered for US and Tel Aviv shares and for the dollar-shekel rate. Tel Aviv prices are in **agorot**, and many days in the series had no value.

## Decision
- Company figures: the SEC's public data, with its rules on request rate and on saying who is asking.
- Announcements (forms 8-K and 6-K): also the SEC, from its list of filings and the pages of each one (T012).
- Prices and the dollar-shekel rate: Yahoo's chart data. It is unofficial, for personal use, and can stop working.
- News: Yahoo Finance's RSS feed of each ticker (compared below). By ticker only, never by name.
- Each source has an interface, a real reader and a fake. What we read is stored with its time, so the app works when a source does not.
- No copied price series or news text in git. Test samples are invented, in the shape of the real answer. SEC samples may be real.

## News sources compared (30 December 2026)

| Source | US and dual-listed | Tel Aviv only | Account | Terms and limits |
|---|---|---|---|---|
| **Yahoo RSS, by ticker** (chosen) | About 20 newest stories; for the largest companies that is a few hours | 151 of the 233 Tel Aviv tickers it knows had stories, mostly English analysis and company releases | No | Allows showing a feed: unchanged, with Yahoo named and a link to the article. No limit is given |
| Yahoo search address | 50 newest, with publisher | Only when asked by name | No | Not a published feed; the terms forbid automated reading without permission |
| Google News RSS | Broad | **Best**: also Israeli papers in English | No | Only "within a personal feed reader for personal, non-commercial use". By name, so namesakes come in |
| GDELT | Broad | Unknown | No | Free, but did not answer in three tries |
| Finnhub | One year | **None**: its documentation says North American companies only | Yes | A key |
| Marketaux | Yes | Not checked | Yes | 25 requests a day, 3 stories each |
| Alpha Vantage | Yes | Not checked | Yes | A key |

Tried on 368 tickers: 2,760 stories, each with a time and a usable link, none twice. 49 tickers were unknown, which the feed shows by a title without a name. 29 of 29 links to Yahoo's own pages opened; those to other sites could not be tried from the cloud machine.

**Yahoo's terms are not clear-cut for a program.** Beside the clause that allows showing its feeds stands the general ban on automated reading without permission, with no exception for feeds. Yahoo may also end a feed, or tell anyone to stop using it, at any time. We use it because a feed is made to be read by programs, for one person, a few times a day. If Yahoo objects, we stop.

**Yahoo files some stories under the wrong company**, by a similar name or ticker, and for a few companies most of them. Electra in Tel Aviv gets an aircraft maker, a refinery and a drug company of that name (16 of 18 stories); Cognyte in New York gets a company with its ticker in Toronto. The feed gives nothing by which code could tell, so the page says it. The example companies had none.

## Consequences
Good: no cost, and a source can be replaced in one place.
Bad: prices rest on an unofficial source. The news feed names no publisher, so the page shows the site of the link. Companies listed only in Tel Aviv have no reports.

## Alternatives
- **Paid market data.** Better coverage, over the budget.
- **Reading exchange web pages.** Fragile, and the terms are unclear.

## Revisit when
Prices fail for more than two trading days, or the owner allows a paid source. Before an agent reads the headlines (phase 2): the feed's terms are about showing them. When Yahoo ends the feed or objects. When the news of Tel Aviv companies is too thin: Google News.

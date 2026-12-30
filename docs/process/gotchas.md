# Gotchas

Traps you cannot see in the code. One or two lines each. Delete one when it stops being true.

## Data sources (seen on 30 December 2026)

- **Tel Aviv prices are in agorot** (`ILA`). Divide by 100 for shekels.
- **Days without a value are common** in Tel Aviv price series. Skip them; never draw them as zero.
- **The same figure has several names** in SEC data. Sales can be `Revenues` or `RevenueFromContractWithCustomerExcludingAssessedTax`, and one company uses different names in different years.
- **Annual and quarterly values sit in the same list.** Choose by the length of the period. The same year appears again in later reports, so take the latest filing.
- **Financial years differ.** Some end in January, September or November.
- **Foreign issuers file annual reports on form 20-F.** The ones tried had no quarterly figures in this data. Some use another accounting taxonomy (`ifrs-full`), which phase 1 marks as not supported.
- **The SEC wants a contact in each request** and allows 10 requests a second (its page "Accessing EDGAR data", read on 30 December 2026). We send at most 4.
- **The `fy` of a value is the year of the report, not of the value.** `sec_answers.py` works out the year's name from the reports about that year.
- **Annual reports hold odd quarterly values,** such as a part of the last quarter's sales. Quarters come only from quarterly reports, so there is never a fourth one.
- **Quarterly reports give cash flow since the start of the year,** so it is often missing after the first quarter.
- **The same figure is sometimes rounded in a later report.** That is not a correction.

## Machine

- Cloud machines start with Node 22. Run `export PATH=/opt/node24/bin:$PATH` before `make setup`.
- Cloud machines: Docker may not be running (`dockerd >/tmp/dockerd.log 2>&1 &`), and a build inside Docker does not trust the machine's proxy. Run `eval "$(bash scripts/cloud_images.sh)"` once in each shell before `make start`, `make journey` or `make verify`.
- Cloud machines come with a browser for one Playwright version, the one in `package.json`. A newer one cannot download its browser there.
- Cloud machines reach only some addresses. `data.sec.gov` and Yahoo's `query1` address answered; `www.sec.gov` did not. The statements inside a report are also single pages (`R2.htm`, `R3.htm` and so on in the report's folder), which a web reading tool may open.
- To see figures without the SEC: `FLOOR_SEC_SAMPLES=/app/samples docker compose up -d api`. `make start` goes back to the SEC.

# Gotchas

Traps you cannot see in the code. One or two lines each. Delete one when it stops being true.

## Data sources (seen on 30 December 2026)

- **Tel Aviv prices are in agorot** (`ILA`). Divide by 100 for shekels.
- **Some are not, although they say so.** 13 of 232 Tel Aviv shares tried, mostly small ones, had shekels before 18 May 2026 and agorot after, all marked `ILA`. `yahoo_answers.py` leaves out what is before such a jump.
- **Days without a value are common** in Tel Aviv price series: every Friday before 2026, and nearly all Sundays are not there at all. Skip them; never draw them as zero.
- **A day without sales (volume 0) that repeats the price before it** was a closed market, and is left out. On three days nearly all Tel Aviv shares have volume 0 and a new price; those count.
- **A few thin Tel Aviv shares slip to a hundredth** for two or three days without sales, then back. Those days are left out.
- **A day of the dollar rate (`ILS=X`) ends up with the value at which it began** in London, so it is the close of the day before, and is stored under that one. Taken as it is dated, it is 0.6% off on average. While the day lasts it holds the live rate. When Yahoo rewrites it is not known: it had 18 hours after the end of the day, so newer ones wait.
- **The last day in the answer is still moving** until its market closes. It is left out until then.
- **Prices are adjusted for splits, not for dividends** (`close`). After a split all older ones change, so only one reading's prices may stand in one chart.
- **Yahoo's list of splits also holds spin-offs,** written like 1281 for 1000, because it lowers the older prices by them. 13 of 150 large companies had one in six years. No profit per share moves with it. `calculations/valuation.py` tells the two apart by the reports, and leaves years out when it cannot.
- **A report's profit per share is in the shares of its own day.** The next report gives the last two years again in new shares, but no report ever gives the older ones again. The real splits tried moved a year by just their size, give or take 1%.
- **A profit per share can be a thousand times too large** in the SEC's data (seen at one company), and more often the number of shares beside it a thousand times too small. Only the first is a reason to leave it out.
- **Nothing in the SEC's data says that a share is an ADR for several others.** Only the first page of a report does, as marked words (`dei:Security12bTitle`). `report_cover.py` reads them.
- **Those marked words can mislead.** Tried on 75 reports of 68 companies: one foreign company has its sign beside "Common Shares", and only the text below says that the traded one is another, which stands for five. Marks stand inside each other, a word is split in two, or the page comes after a whole yearly report. So when the text speaks of shares that stand for others and the name does not, there is no number.
- **A company with a profit per share for each kind of its shares has none in the SEC's data** (seen at a card network, an insurer and a home builder). Some others give only the one "from continuing operations".
- **A share that was taken off the market** answers with one single day, or with none.
- **Yahoo refuses about half of the requests with a bare name** (429). `Mozilla/5.0 (compatible; research-floor/1.0)`, the usual form for a program that says its name, was never refused.
- **The same figure has several names** in SEC data. Sales can be `Revenues` or `RevenueFromContractWithCustomerExcludingAssessedTax`, and one company uses different names in different years.
- **Annual and quarterly values sit in the same list.** Choose by the length of the period. The same year appears again in later reports, so take the latest filing.
- **Financial years differ.** Some end in January, September or November.
- **Foreign issuers file annual reports on form 20-F.** The ones tried had no quarterly figures in this data. Some use another accounting taxonomy (`ifrs-full`), which phase 1 marks as not supported.
- **The SEC wants a contact in each request** and allows 10 requests a second (its page "Accessing EDGAR data", read on 30 December 2026). We send at most 4.
- **The `fy` of a value is the year of the report, not of the value.** `sec_answers.py` works out the year's name from the reports about that year.
- **Annual reports hold odd quarterly values,** such as a part of the last quarter's sales. Quarters come only from quarterly reports, so there is never a fourth one.
- **Quarterly reports give cash flow since the start of the year.** `companies/page.py` works out the second and third quarter, unless reports of different years counted the two times differently.
- **Some companies name no operating profit** (seen at a large drug maker). Profit before tax without `NonoperatingIncomeExpense` is one only when nothing else, such as interest, stands between them. In 152 companies about 3 of 10 filings had something there, so `sec_answers.py` also wants sales without the costs to give the same amount.
- **The same figure is sometimes rounded in a later report.** That is not a correction.
- **A report's page has no structure that can be trusted.** The same item heading stands in the contents, on top of pages and in sentences. Tables are also used for layout, headings and page footers, one shown figure is often three cells, and a raised "2" beside a figure is a note. The rules are in `report_page.py`, `report_tables.py` and `report_parts.py`: try each change on many real reports, not only on the samples.
- **Some companies write no item headings,** only a table that says on which pages the items are (seen at Intel, GE, ASML and BP). Their parts are "not found", and that is right.
- **After a change to those rules, raise `RULES`** in `report_parts.py`. Otherwise reports already read keep their old passages. The old edition stays stored, with its numbers.
- **`www.sec.gov` holds the reports themselves** and refuses a request without a contact address. So real reports are read on the owner's Mac.
- **An announcement has no title and no word for its kind in the SEC's list,** only the numbers of its items for an 8-K (9.01 just says that exhibits are there) and nothing for a 6-K. The title we show is the first real heading of the press release, which in a 6-K often stands below the signature. The size in the list is that of the whole filing, not of its page.
- **Which file is the press release** stands only on the filing's index page (`...-index.htm`), as its type `EX-99.1`. File names say nothing.
- **Slides in a 6-K are often pictures,** with their words beside them in white type of 1 px or 0.1 pt. Those words are left out like all hidden text, and `in_pictures` says that the page was not really read.
- **An announcement is read once.** A change to the rules in `filings.py` or `report_page.py` does not change the ones already stored.

- **Yahoo's news feed answers for an unknown ticker too,** with a title that names none. A known one without stories keeps its name in the title.
- **Yahoo's news feed holds about 20 stories,** in no order. For the largest companies that is a few hours, so days without a refresh leave a gap.
- **Some stories in it are about another company with a similar name or ticker,** in both markets, and for a few companies most of them: 16 of 18 for Electra in Tel Aviv, the only one for Zur Shamir. Cognyte in New York (CGNT) gets a company with that ticker in Toronto.

## AI calls (seen on 30 December 2026)

- **A key in the shell wins over `.env`** in Compose. So ours is called `FLOOR_ANTHROPIC_API_KEY` there, and a key of another project is never used by accident.
- **The Console's spending limit and an empty credit come as an ordinary error 400,** told apart only by their words. If those change, the owner sees "did not accept the request" instead.
- **Anthropic's Python SDK checks no types.** An answer that is no message comes back as it is. `llm/claude.py` checks the token counts before they become a cost.
- **The SDK's errors and its DEBUG logs can hold what was sent.** `llm` passes on the kind of error only, and `core/logs.py` keeps those logs quiet.

## Agent runs (LangGraph 1.3, seen on 31 December 2026)

- **By default a step is saved while the next one already runs.** Only `durability="sync"` saves it first, which is what keeps a paid answer from being paid twice.
- **It sends traces to an outside service when `LANGSMITH_TRACING` is set** anywhere in the environment. `graph.py` turns that off in code, and a test holds it.
- **It makes its own tables** (`checkpoint*`), not our migrations. `floor.prepare` does it at the start of the app. Its connection must be in autocommit.
- **What a step returns must be plain data** (dicts, lists, words): other types come back from the database as something else, or not at all.

## Daily runs (T010)

- **A start of the app may begin a run at once,** when the last due hour has none. In a copy of the app, set `FLOOR_DAILY_ON=false` before the first start, as the tests' copy does.
- **While the computer sleeps, no time passes for a program.** So the thread looks at the clock each minute, and just after waking a source may not answer yet: such steps are asked again in two more rounds.

## Machine

- Cloud machines start with Node 22. Run `export PATH=/opt/node24/bin:$PATH` before `make setup`.
- Cloud machines: Docker may not be running (`dockerd >/tmp/dockerd.log 2>&1 &`), and a build inside Docker does not trust the machine's proxy. Run `eval "$(bash scripts/cloud_images.sh)"` once in each shell before `make start`, `make journey` or `make verify`.
- Cloud machines come with a browser for one Playwright version, the one in `package.json`. A newer one cannot download its browser there.
- Cloud machines reach only some addresses. `data.sec.gov` and Yahoo's `query1` address answered; `www.sec.gov` did not. `feeds.finance.yahoo.com` has to be allowed in the environment's settings. The statements inside a report are also single pages (`R2.htm`, `R3.htm` and so on in the report's folder), which a web reading tool may open.
- To see figures without the SEC: `FLOOR_SEC_SAMPLES=/app/samples docker compose up -d api`. `make start` goes back to the SEC. `FLOOR_PRICES_INVENTED=true` does the same for prices, `FLOOR_NEWS_INVENTED=true` for news, and `FLOOR_AI_INVENTED=true` for the AI model. Its calls count in the ledger, so try it in a copy with its own database, not in the owner's app.

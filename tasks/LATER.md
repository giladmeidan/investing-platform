# Later

Work put off on purpose. Each entry names what brings it back. Whoever writes a brief takes in the entries that belong to it.

- **A fresher dollar rate.** The rate of a day is used from 18 hours after the next one is over, because it is not known when Yahoo rewrites it. When the owner converts often, look at the answer some hours after midnight in London, and on a Saturday, and lower `rate_settles_hours`.
- **Companies that report in `ifrs-full`.** When one is on the owner's list.
- **Fourth quarters, calculated** from the year and the nine months before it. T011 did the same for the cash flow of second and third quarters. When the owner or the analyst (T008) needs a full row of quarters.
- **A value that a later report only rounds, below a thousand million.** 459.7 million repeated as 460 counts as another value, so it is marked "corrected", and the next quarter's cash flow is not found (T011, one steel maker). When one is on the owner's list.
- **Cash flow under the name `...ContinuingOperations`.** A few companies give only that one (T011), and it leaves out what a sold business brought in. When one is on the owner's list.
- **Corrections that a company files between two annual reports (form 8-K).** Now they show with the next annual report. When one is found that matters.
- **Hooks that refuse risky commands.** When sessions often run on the owner's Mac.
- **Splitting CI into parallel parts.** When the gate takes longer than 10 minutes.
- **Traces and dashboards for agent runs (OpenTelemetry, Grafana).** When Floor activity does not show why a run was slow or failed.
- **Search by meaning (pgvector).** When Ask cannot find what is in the files.
- **Sign-in and cloud hosting.** When the owner wants to use it away from the Mac.
- **More news for Tel Aviv companies, from Google News.** Its feed had far more on Bezeq than Yahoo's, but it is for personal feed readers only and searches by name. When the owner misses news on one of them.
- **Reports without item headings** (seen at Intel, GE, Citigroup, Honeywell and about half of the 20-F filers tried), or whose item only points to a title elsewhere in the same file (Chevron, American Electric Power). Their contents say on which pages an item is, so the parts could be found by page. When one of them is on the owner's list and its file lacks a part.
- **A page footer with the page number in its middle** stays in a report's text (seen at one utility, 71 times). When such lines disturb the analyst (T008).
- **A title without its item number that is not bold, or not the item's usual title,** inside a part. The app cannot see that another item begins there. When a real report does so.
- **A 20-F without a heading for item 3,** whose risks begin under "3.D." and whose page tops say "Item 3D": the risks then begin at the first page top, and the page before it is lost. Seen only in invented reports. When a real report does so.
- **Reports without any bold or capitals in their headings.** There a line that only names another item looks like a heading, and a part can end or begin at it. When a real report does so.
- **Small flaws in the columns of tables,** seen in the 237 reports: 4 rows of one report have an amount one column too far left; signs other than $, €, £, ¥ and ₪ ("￦", "Rs.") stand in a cell of their own, and in three tables that moves the first year's figure one cell to the right of its title. When an agent reads a figure from a table wrongly (T008, T009).
- **Raised figures and tables of one line:** `10` with a raised 6 reads as `10 [6]`, and a table of one line loses an empty column. When a real report's meaning suffers.
- **Text that is hidden by other means than its own style or a simple rule,** such as a script, a picture laid over it, a colour like its ground, or a rarer form of rule (`calc()`, `polygon()`, `.a.b`, `.a > .b`). Such text is shown and could reach a model, as data only. When one is seen in a real report.
- **Hiding stories about a namesake.** When one shows up on the owner's list; a later agent could also judge it.
- **Links that open an earlier paragraph** (3 of 94 in the first real files). The app makes a link longer until no earlier passage starts the same, but it holds only three parts of a report. When the owner lands in a wrong place.
- **Facts that the check takes from the reader** are only counted in the log, not on the page (3 to 11 of 60 to 101 in a file), and their text is not kept. When a file misses something that matters.
- **The notes to the accounts are not read,** so a one-off payment that only stands there is missed (Apple's taxes, T008). When the fact checker or the owner misses it.
- **A model that refuses one piece of a report each time** blocks that company's file, and each press of the button pays for one more try until the run's limit. When it happens once.
- **Quarters in tables with two rows of titles.** The check knows three months from nine only where a title stands above the column. When the fact checker (T009) or a reader finds such a mistake in a real file.
- **Comparing the ledger with the Claude Console's cost.** One tiny call was too small to show there in cents, and the owner said to go on without it (T006). After the first real runs of T008: compare a day's tokens and cost.
- **What the fact checker cannot see:** it gets only the passages that a sentence names. A one-off amount or a limit in the next paragraph is missed, and so is a sentence that loses its sense when the one before it is taken out. When the owner or a reading of real files finds one that misleads: give it the neighbouring passages, and measure the cost.
- **What the fact checker sees and still lets stand:** a sentence that leaves out a limit, a one-off or the bad half of its own passage. Its question names this since version 5, and the last real file still had four such sentences (T009, AC6). When a file misleads the owner, or the questions change for another reason: ask it first what the passage says against the sentence.
- **A button that stops the files the owner asked for.** The switch stops the daily run only. When the owner presses "Write the files" and regrets it.
- **A choice of hour on the screen.** Now `FLOOR_DAILY_HOUR_UTC` in `.env`. When the owner changes it more than once.
- **Web search for the agents.** At the end of phase 3, when we know what the ideas miss. It costs 1 cent a search plus tokens, brings in text of unknown quality, and ADR-006 allows no such tool today.
- **Sales of shares by a company's own managers (form 4).** Free at the SEC. When the challenger should have known of one.
- **Reading stored announcements again after better reading rules.** They are read once (T012), unlike reports. When a fault in the rules is found that matters for ones already stored.
- **Attachments of an announcement other than exhibits 99,** such as contracts. The page says that they are only in the original. When an idea needs one.
- **Poor titles of some announcements** (T012): a headline over two headings of which only the second is taken ("FOR THE THIRD QUARTER OF 2026"), a chapter's name in place of the headline, a stray dash at the end. When the owner stumbles over one, or an agent uses titles.

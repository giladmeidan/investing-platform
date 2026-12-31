# Demo of phase 2: true company files, by itself

About 15 minutes, and some waiting while files are written. You need the app on your computer, updated to the end of phase 2, with your Claude key in `.env`.

**What costs money:** only step 2. A file has cost 6 to 9 cents so far. The screen shows the highest it can cost, 0.50 USD for each company, and all of it counts in the 7 USD a month.

## 1. What ran by itself (3 minutes, free)

Open http://127.0.0.1:3100 and choose **Floor activity**.

- **Automatic runs** is on, and says when the next run is.
- Under **Runs,** the newest one says when it was due and when it really ran. It began by itself after the app started.
- Each company has a line: reports, prices, news and file. After an update to phase 3 it also names announcements, and the first run takes longer. None had a file written that you did not ask for. `make refresh` makes no line here: it is the button, not the daily run.

## 2. Have the files written (2 minutes, then waiting; costs money)

Under **Files to write,** read which companies are named and what it costs at most. Press **Write the files**.

They are written one after the other, 2 to 3 minutes each. You can leave the page, and look at step 5 meanwhile. One that fails says why and is tried again on the next days.

## 3. Read one file (5 minutes)

Open **Companies,** choose a company you know well, then **Read the file**.

- Click the source of three sentences. A passage opens in the company's own report, a figure shows its report.
- On top it says how many sentences a second model compared with their sources. Below you see what the checker corrected or took out, and why.
- Is a sentence true but misleading? That is the known weakness, see below. Tell us which one.

A company without reports the app can read says why it has no file.

## 4. What it cost (1 minute)

On **Floor activity,** see **AI spending**: both months beside their limits. Open one line under **AI calls** to see each call and its price.

## 5. Figures that were missing (2 minutes, free)

Open a company and look at **Operating cash flow** in the quarters. A second or third quarter marked **calculated** opens to the two figures it comes from. Each links to its report.

## 6. The next morning (2 minutes)

Let the Mac sleep over night. When you open it, a new run appears on Floor activity within some minutes. Without a new report no file is written and it cost nothing. It then says **Nothing new.**, or, after an update to phase 3, which companies announced something.

## Is phase 2 done?

| It should | Step |
|---|---|
| Have a file for every company that files with the SEC, and say why for the others | 2, 3 |
| Open the passage or figure behind every sentence | 3 |
| Call a file checked only when the fact checker finished | 3, and the marks in `docs/plan/retro-phase-2.md` |
| Never pass the spending limits, and show what was spent | 4 |
| Pick up what is new by itself, also after a sleep, and pay nothing when nothing is new | 1, 6 |

**Known gaps:** a sentence may leave out a limit or a one-off that its own passage names. Some reports have no part the app can find, and the file says which it did without. There is no fourth quarter. A new report comes when a company files one, so that part of the last line may take weeks to see on your computer; it was tried on a test copy.

The switch on Floor activity turns the daily run off. `make stop` stops the app and keeps the data.

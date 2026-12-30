# Demo of phase 1: real data on screen

About 15 minutes. You need the app's folder on your computer and Docker Desktop running. Nothing here costs money, and there is no AI in it yet.

Open Terminal and go to the app's folder first, for example `cd ~/investing-platform`.

**Only if you never did it before** (skip this if the app already shows your companies and their figures):

- **Contact address for the SEC:** `cp -n .env.example .env`, then `open -e .env` on a Mac. Put an email address after `SEC_CONTACT=` and save.
- **Your own companies:** `cp -n config/companies.example.yaml config/companies.local.yaml`, then `open -e config/companies.local.yaml`. Change the lines and save. Without this file you see four example companies.

## 1. One command starts it (3 minutes)

```
git pull
make start
```

The first time takes a few minutes. It ends with `The Research Floor is open at http://127.0.0.1:3100`. Open that address. The bottom of the menu says **Database connected**.

## 2. Read everything again (3 minutes)

```
make refresh
```

One line for each report, price and news reading. Each should say `updated`. A company without SEC reports says `limited`. Without a contact address it says how to add one, reads only prices and news, and ends with `Error 1`. If one says something else, the last data stays, and its page says what went wrong.

## 3. A company that files with the SEC (3 minutes)

Open **Companies** and choose one.

- **Share price:** choose **5 years**, then **USD** and **ILS**. The rate and its day appear beside the price.
- **Financial years:** click any figure. The company's own report opens in a new tab. Find the same figure in it.
- **News,** at the bottom: click a headline. The article opens in a new tab.

## 4. A company from Tel Aviv only (2 minutes)

Choose a company marked **Limited**. If your list has none, skip this.

- The price is in shekels, not agorot. Compare it with your bank's site, where it may be in agorot: 100 agorot are one shekel.
- It says why there are no figures.
- It has fewer stories, or "No recent news found".

## 5. Without the internet (3 minutes)

Turn the Wi-Fi off, and open a company. Everything is still there. Press **Refresh**: after up to a minute, red lines say what failed and from when the data is. Turn the Wi-Fi on and press **Refresh** again: the lines go away.

## 6. A failing check stops a merge (1 minute)

Open [pull request 3](https://github.com/giladmeidan/investing-platform/pull/3). It carried a test that failed on purpose, and GitHub refused to merge it. Its description quotes the refusal, and the commit with the failing test still has a red cross. It was merged only after that test was taken out.

## Is phase 1 done?

| It should | Step |
|---|---|
| Start with one command | 1 |
| Open every company on your list, with figures where it files with the SEC | 2, 3 |
| Link every figure to its report | 3 |
| Label what is missing or old, and show Tel Aviv prices in shekels | 3, 4 |
| Open without the internet, with the last data and its date | 5 |
| Stop a merge when a check fails | 6 |

**Known gaps:** quarterly cash flow is often missing after the first quarter. A few companies name a figure in a way the app does not know, and it then says "not found". News of Tel Aviv companies is thin, and Yahoo files some stories under a company with a similar name or ticker: for a few companies, most of them.

`make stop` stops the app and keeps the data.

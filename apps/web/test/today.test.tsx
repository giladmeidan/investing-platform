// The daily note, as the server writes it.
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { Today } from "../components/today";
import {
  changeOf,
  type Close,
  closeValue,
  type Note,
  type TodayPage,
} from "../lib/today";

const close: Close = {
  name: "S&P 500",
  ticker: null,
  state: "new",
  value: "6000.5",
  currency: null,
  day: "2026-12-30",
  change: -0.0123,
  since: "2026-12-29",
  source: "Yahoo",
};
const ko: Close = {
  ...close,
  name: "Coca-Cola",
  ticker: "KO",
  value: "71.2",
  currency: "USD",
  change: 0.031,
};
const dollar: Close = { ...close, name: "US dollar", value: "3.65432", currency: "ILS" };
const said: Note["sentences"][number] = {
  text: "Coca-Cola names a new <b>head</b>.",
  ticker: "KO",
  company: "Coca-Cola",
  finding: null,
  why: "",
  quotes: ["a new head"],
  sources: [
    {
      kind: "announcement",
      name: "0000000001-26-000001 4",
      ticker: "KO",
      number: "0000000001-26-000001",
      form: "8-K",
      filed_on: "2026-12-30",
      passage: 4,
      passage_kind: "text",
      text: "The board chose a new head.",
      url: "https://www.sec.gov/x#4",
    },
  ],
};
const note: Note = {
  day: "2026-12-30",
  since: "2026-12-29",
  made_at: "2026-12-31T04:01:00Z",
  late: false,
  state: "quiet",
  why: null,
  sentences: [],
  refused: [],
  indexes: [close],
  dollar,
  moves: [ko],
  more_moves: 0,
  without_close: [],
  unpriced: [],
  reports: [],
  announcements: [],
  unread: [],
  left_out: 0,
  no_filings: ["BEZQ.TA"],
  withheld: 0,
  cut: false,
  cost: "0",
  prompts: null,
  answered_by: null,
  writer: null,
  checker: null,
};
const page: TodayPage = {
  note,
  newest: note.day,
  old: false,
  days: [note.day],
  more: 0,
};
// The clock of `Retry` needs the app's router, so nothing here is under way.
const html = (some: Partial<Note>, of: Partial<TodayPage> = {}) =>
  renderToStaticMarkup(<Today page={{ ...page, note: { ...note, ...some }, ...of }} />);
const words = (text: string) =>
  text
    .replace(/<[^>]+>/g, "")
    .replaceAll("&#x27;", "'")
    .replaceAll("&quot;", '"')
    .replaceAll("&amp;", "&");
const shown = (some: Partial<Note>, of: Partial<TodayPage> = {}) => words(html(some, of));

test("a quiet day says so, and what it cost", () => {
  const text = shown({});
  expect(text).toContain("Note for 30 Dec 2026");
  expect(text).toContain("What came after 29 Dec 2026, up to the close of 30 Dec 2026.");
  expect(text).toContain(
    "No company on your list filed a report or an announcement with the SEC.",
  );
  expect(text).toContain("No AI was asked for it. It cost $0.");
  expect(text).toContain("Not looked at: BEZQ.TA.");
  expect(text).toContain("One US dollar" + "ILS 3.6543");
  expect(text).toContain("Coca-Cola" + "USD 71.20");
});

test("a value stands with its day, and a missing one says so", () => {
  expect(closeValue(close)).toBe("6,000.50");
  expect(changeOf(close)).toBe("−1.2% since 29 Dec 2026");
  expect(changeOf(ko)).toBe("+3.1% since 29 Dec 2026");
  expect(changeOf({ ...close, change: null, since: null })).toBe(
    "nothing to compare it with yet",
  );
  expect(changeOf({ ...close, state: "same" })).toBe("no new close");
  expect(changeOf({ ...close, state: "same", day: null })).toBe("no close yet");
  expect(changeOf({ ...dollar, state: "missing" })).toBe("rate not read");
});

test("a sentence stands with its source, and outside text is only text", () => {
  const some = {
    state: "written" as const,
    sentences: [said],
    writer: "writer-x",
    checker: "checker-x",
    prompts: 1,
    answered_by: "Claude",
    cost: "0.021",
  };
  expect(html(some)).toContain("&lt;b&gt;head&lt;/b&gt;");
  expect(html(some)).toContain('href="/companies/KO/announcements/0000000001-26-000001"');
  const text = shown(some);
  expect(text).toContain("Source: announcement of 30 Dec 2026, 4");
  expect(text).toContain("The words that decided: a new head");
  expect(text).toContain("without seeing any price");
  expect(text).toContain("Written with writer-x, checked with checker-x");
});

test("what did not stand is folded away with its reason", () => {
  const refused = [{ ...said, finding: "by_code" as const, why: "It names no source." }];
  const text = shown({ state: "written", refused });
  expect(text).toContain("Nothing that the editor wrote passed the checks.");
  expect(text).toContain("1 sentence taken out by the checks");
  expect(text).toContain("Refused by the check by code. It names no source.");
  expect(shown({ state: "written", left_out: 1 })).toContain("Nothing that the editor");
  expect(shown({ state: "written" })).toContain("The editor found only routine in it.");
});

test("without the editor's text the list still stands", () => {
  const text = shown({ state: "failed", why: "The limit is used up." });
  expect(text).toContain("The editor's text is missing. The limit is used up. The list");
  expect(text).toContain("+3.1%");
  expect(text).not.toContain("No AI was asked");
  expect(text).toContain("did not finish it. It cost $0.");
});

test("what could not be read is said, never a quiet day", () => {
  const text = shown({
    unread: ["AAPL"],
    moves: [],
    without_close: ["KO"],
    unpriced: ["TSEM"],
  });
  expect(text).toContain("not every company could be read");
  expect(text).toContain(
    "Something may be missing. The SEC did not give the filings of AAPL",
  );
  expect(text).toContain("No new close: KO.");
  expect(text).toContain("No price to compare: TSEM.");
});

test("a new report and an announcement open in the app and at the SEC", () => {
  const text = html({
    reports: [
      {
        ticker: "KO",
        name: "Coca-Cola",
        report: {
          form: "10-Q",
          filed_on: "2026-12-30",
          period_end: "2026-11-30",
          url: "https://www.sec.gov/r",
        },
      },
    ],
    announcements: [
      {
        ticker: "KO",
        name: "Coca-Cola",
        announcement: {
          number: "0000000001-26-000001",
          form: "8-K",
          items: ["5.02"],
          filed_on: "2026-12-30",
          url: "https://www.sec.gov/a",
          title: "",
          state: "waiting",
          problem: null,
        },
      },
    ],
  });
  expect(words(text)).toContain("New report of Coca-Cola" + "Filed 30 Dec 2026.");
  expect(words(text)).toContain(
    "Directors and managers" + "Filed 30 Dec 2026. Text not read yet.",
  );
  expect(text).toContain('href="https://www.sec.gov/r"');
  // Without its text there is nothing to open in the app.
  expect(text).not.toContain("/companies/KO/announcements/");
});

test("no note, an older one and an old one say so", () => {
  const none = (of: Partial<TodayPage>) =>
    words(renderToStaticMarkup(<Today page={{ ...page, note: null, ...of }} />));
  expect(none({ newest: null, days: [] })).toContain("There is no daily note yet.");
  expect(none({})).toContain("There is no note for that day. Open the newest");
  expect(shown({}, { newest: "2026-12-31" })).toContain("An older note.");
  expect(shown({}, { old: true })).toContain("This note is old.");
  expect(shown({ late: true })).toContain("later than usual");
  const days = ["2026-12-30", "2026-12-29"];
  expect(shown({}, { days })).toContain("All 2 notes");
  expect(shown({}, { days, more: 3 })).toContain("The last 2 notes");
});

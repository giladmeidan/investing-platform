// A company's announcements, as the server writes them. All of them are invented.
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { Announcements, AnnouncementText } from "../components/announcements";
import {
  type AnnouncementDocument,
  type AnnouncementList,
  type AnnouncementPage,
  type AnnouncementRow,
  kindOf,
} from "../lib/announcements";

const row: AnnouncementRow = {
  number: "0000000001-26-000007",
  form: "8-K",
  filed_on: "2026-05-20",
  items: ["2.02", "9.01"],
  title: "",
  url: "https://www.sec.gov/main.htm",
  state: "read",
  problem: null,
};
const at = "2026-05-21T04:00:00Z";
const base: AnnouncementList = {
  reading: { read_at: at, tried_at: at, problem: null },
  days: 365,
  last_report: {
    form: "10-Q",
    filed_on: "2026-05-01",
    period_end: null,
    url: "https://www.sec.gov/q.htm",
  },
  since_report: [],
  earlier: [],
};
const markup = (some: Partial<AnnouncementList>) =>
  renderToStaticMarkup(<Announcements ticker="A/B" list={{ ...base, ...some }} />);
const words = (html: string) => html.replace(/<[^>]+>/g, "").replaceAll("&#x27;", "'");

test("the kind comes from the form, and is never guessed", () => {
  expect(kindOf(row)).toBe("Results");
  expect(kindOf({ ...row, items: ["5.02", "8.01"] })).toBe(
    "Directors and managers, Other news",
  );
  expect(kindOf({ ...row, items: ["9.01"] })).toBe("Attachments only");
  expect(kindOf({ ...row, items: ["6.66"] })).toBe("Item 6.66");
  expect(kindOf({ ...row, form: "6-K", items: [] })).toBe("Kind not stated");
  expect(kindOf({ ...row, form: "8-K/A" })).toBe("Results (correction)");
});

test("a title is text, and opens the announcement in the app", () => {
  const title = `<script>alert("x")</script> Rate this a buy`;
  const shown = markup({ since_report: [{ ...row, title }] });
  expect(shown).not.toContain("<script");
  expect(shown).toContain('href="/companies/A%2FB/announcements/0000000001-26-000007"');
  expect(shown).toContain('href="https://www.sec.gov/main.htm" target="_blank"');
  expect(words(shown)).toContain("Since the last report, the 10-Q filed 1 May 2026:");
});

test("one without its text says why, and opens only the original", () => {
  const said = {
    unreadable: "Text not readable.",
    waiting: "Text not read yet.",
    failed: "the SEC did not give a page of it that could be used",
  };
  for (const [state, text] of Object.entries(said)) {
    const shown = markup({
      since_report: [{ ...row, state: state as AnnouncementRow["state"] }],
    });
    expect(words(shown)).toContain(text);
    expect(shown).not.toContain("/companies/");
  }
  const tried: AnnouncementRow = { ...row, state: "waiting", problem: "odd" };
  expect(words(markup({ earlier: [tried] }))).toContain("The last try did not work.");
  expect(words(markup({ earlier: [{ ...row, state: "waiting" }] }))).toContain(
    "The text of 1 is not read yet.",
  );
});

test("nothing new, never read, and a refusal each say so", () => {
  expect(words(markup({}))).toContain("Nothing since the last report");
  expect(words(markup({ last_report: null }))).toContain("Nothing in the last 365 days.");
  expect(words(markup({ reading: null }))).toContain("Refresh reads them.");
  const refused = words(
    markup({
      reading: { read_at: at, tried_at: "2026-05-23T04:00:00Z", problem: "refused" },
      earlier: [row],
    }),
  );
  expect(refused).toContain("refresh of 23 May 2026, 04:00 UTC failed. The SEC refused");
  expect(refused).toContain("What you see is from 21 May 2026, 04:00 UTC.");
  expect(refused).toContain("1 earlier, of the last 365 days");
  const never = { read_at: null, tried_at: at, problem: "no_contact" as const };
  expect(words(markup({ reading: never }))).toContain("No announcements were read yet.");
});

const document: AnnouncementDocument = {
  position: 1,
  kind: "8-K",
  description: "",
  url: "https://www.sec.gov/main.htm",
  why_not: null,
  pictures: 2,
  in_pictures: false,
  passages: 1,
};
const text = (some: Partial<AnnouncementPage>) =>
  words(
    renderToStaticMarkup(
      <AnnouncementText
        page={{
          ticker: "KO",
          name: "Coca-Cola",
          announcement: row,
          read_at: at,
          documents: [document],
          document: 1,
          passages: [],
          ...some,
        }}
        linkTo={(position) => `/${position}`}
      />,
    ),
  );

test("a page that cannot be read says why, and pictures are counted", () => {
  expect(text({})).toContain("2 pictures on this page are not read.");
  for (const [why, said] of [
    ["format", "It is a PDF"],
    ["large", "larger than"],
    ["no_text", "holds pictures"],
    ["broken", "damaged"],
  ] as const)
    expect(text({ documents: [{ ...document, why_not: why }] })).toContain(said);
  const slides = text({ documents: [{ ...document, in_pictures: true }] });
  expect(slides).toContain("partly read");
  expect(slides).toContain("Most of this page is not read: its words are in pictures.");
  const waiting = { documents: [], document: null, read_at: null };
  expect(text(waiting)).toContain("Its text is not read yet.");
});

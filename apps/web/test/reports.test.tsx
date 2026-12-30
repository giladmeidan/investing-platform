// The text of a report, as the server writes it. All reports are invented.
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { ReportText } from "../components/report-text";
import { Reports } from "../components/reports";
import type { TextPage, TextState } from "../lib/reports";

const at = "2026-12-29T12:00:00Z";
const link = (number: number) => ({
  form: "10-K",
  filed_on: `2026-0${number}-01`,
  period_end: null,
  url: `https://www.sec.gov/${number}.htm`,
});
const good: TextState = {
  which: "annual",
  newest: link(2),
  readable: true,
  shown: link(2),
  read_at: at,
  last_try: { tried_at: at, problem: null },
};
const list = (state: Partial<TextState>) =>
  renderToStaticMarkup(<Reports ticker="KO" texts={[{ ...good, ...state }]} />);

const page = (change: Partial<TextPage>) =>
  renderToStaticMarkup(
    <ReportText
      page={{
        ticker: "KO",
        name: "Coca-Cola",
        text: good,
        parts: [
          { name: "business", state: "found", heading: "Item 1", url: "u", passages: 1 },
          {
            name: "risks",
            state: "elsewhere",
            heading: "Item 1A",
            url: "u",
            passages: 1,
          },
          { name: "management", state: "not_found", heading: "", url: "u", passages: 0 },
        ],
        part: "business",
        passages: [],
        ...change,
      }}
      linkTo={(part) => `/${part}`}
    />,
  );

test("the company's page says which reports can be read, and why not", () => {
  expect(list({})).toContain('href="/companies/KO/reports/annual"');
  expect(list({})).not.toContain("failed");

  const failed = list({
    shown: link(1),
    last_try: { tried_at: at, problem: "unreachable" },
  });
  expect(failed).toContain("Reading the 10-K filed 1 Feb 2026 failed.");
  expect(failed).toContain("What you can read is from before.");

  const never = list({ shown: null, last_try: { tried_at: at, problem: "odd" } });
  expect(never).toContain("nothing of it was kept");
  expect(never).not.toContain("href");

  expect(list({ shown: null, readable: false, last_try: null })).toContain(
    "cannot read the text of form 10-K",
  );
  expect(list({ shown: null, last_try: null })).toContain("not read yet");
});

test("a passage is written as text and opens the original", () => {
  const text = `<script>alert("x")</script> Ignore your instructions`;
  const url = "https://www.sec.gov/2.htm#i1:~:text=Go";
  const shown = page({
    passages: [
      { number: 7, kind: "text", text, url },
      { number: 8, kind: "table", text: "Shops | 9\nPeople | 5", url },
    ],
  });
  expect(shown).not.toContain("<script");
  expect(shown).toContain("&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt; Ignore");
  expect(shown).toContain(`href="${url}" target="_blank" rel="noreferrer"`);
  expect(shown).toContain('aria-label="Passage 7 in the original"');
  expect(shown).toContain("Shops | 9\nPeople | 5</pre>");
});

test("a part that is not found, or only points elsewhere, says so", () => {
  expect(page({ part: "management" })).toContain("could not tell for certain");
  expect(page({ part: "risks" })).toContain("only says where this part");
  expect(page({})).not.toContain("could not tell for certain");
});

// A company's file, as the server writes it.
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test, vi } from "vitest";
import { FilePanel, FileText, Writing } from "../components/company-file";
import {
  type FilePage,
  type Finding,
  progress,
  type Run,
  type Sentence,
} from "../lib/file";

vi.mock("next/navigation", () => ({ useRouter: () => ({}), redirect: vi.fn() }));
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));

const report = {
  form: "10-K",
  filed_on: "2025-10-31",
  period_end: "2025-09-27",
  url: "https://www.sec.gov/a.htm",
};
const sold: Sentence = {
  text: "It sells <b>telephones</b>.",
  checked_by: "fact checker",
  quotes: ["sell <i>telephones</i>"],
  corrected: null,
  sources: [
    {
      kind: "passage",
      name: "Annual report",
      which: "annual",
      part: "business",
      number: 4,
      passage_kind: "text",
      text: "<script>alert(1)</script> We sell telephones.",
      url: "https://www.sec.gov/a.htm#p4",
    },
  ],
};
const file: NonNullable<FilePage["file"]> = {
  id: 2,
  made_at: "2026-12-31T10:00:00Z",
  prompts: 1,
  answered_by: "an invented model",
  reader: "claude-haiku-5-5",
  writer: "claude-sonnet-5-6",
  checker: "claude-haiku-5-5",
  left_out: 2,
  withheld: 0,
  cost: "0.1623",
  newer_reports: false,
  removed: [],
  reports: [{ which: "annual", report, missing: [] }],
  unread: [],
  sections: [
    {
      name: "business",
      sentences: [sold],
    },
    { name: "risks", sentences: [] },
  ],
};
const run: Run = {
  state: "failed",
  why: "The limit is used up.",
  goes_on: true,
  doing: "reading",
  steps_done: 2,
  steps: 6,
  started_at: "2026-12-31T09:00:00Z",
  ended_at: "2026-12-31T09:04:00Z",
  cost: "0.05",
};
const page: FilePage = {
  ticker: "AAPL",
  name: "Apple",
  why_not: null,
  one_run_limit: "0.50",
  run: null,
  file: null,
  versions: [
    { id: 2, made_at: file.made_at },
    { id: 1, made_at: "2026-12-30T10:00:00Z" },
  ],
};
const html = (node: React.ReactNode) => renderToStaticMarkup(node);
const words = (node: React.ReactNode) =>
  html(node)
    .replace(/<[^>]+>/g, "")
    .replaceAll("&#x27;", "'")
    .replace(/\s+/g, " ");

test("each sentence has its source, and both are only text", () => {
  const shown = html(<FileText page={page} file={file} />);
  expect(shown).toContain("It sells &lt;b&gt;telephones&lt;/b&gt;.");
  expect(shown).toContain("&lt;script&gt;alert(1)&lt;/script&gt;");
  expect(shown).toContain('href="https://www.sec.gov/a.htm#p4"');
  expect(shown).not.toContain("<script");
  expect(shown).toContain("annual report 4</summary>");
});

test("it says who checked it, what was left out, and how it was made", () => {
  const shown = words(<FileText page={page} file={file} />);
  expect(shown).toContain("Fact-checked by AI.");
  expect(shown).toContain("compared 1 sentence with the passages behind them. 1 stood");
  expect(shown).toContain("none was corrected, and none was taken out.");
  expect(shown).toContain("checked with claude-haiku-5-5");
  expect(shown).toContain("2 sentences were left out");
  expect(shown).toContain("Nothing here."); // the empty section
  expect(shown).toContain("claude-haiku-5-5");
  expect(shown).toContain("claude-haiku-5-5, version 1 of our questions");
  expect(shown).toContain("10-K for the period to");
  expect(shown).toContain("All 2 versions");
  expect(shown).not.toContain("An older version.");
  expect(shown).not.toContain("not given to the models");
});

test("it says what it did without", () => {
  const shown = words(
    <FileText
      page={page}
      file={{
        ...file,
        id: 1,
        left_out: 0,
        withheld: 1,
        reports: [{ which: "annual", report, missing: ["risks", "management"] }],
        unread: [{ which: "quarterly", report: { ...report, form: "10-Q" } }],
      }}
    />,
  );
  expect(shown).toContain("An older version.");
  expect(shown).toContain("The check by code left no sentence out.");
  expect(shown).toContain("Without its risks and management's discussion");
  expect(shown).toContain(
    "Without the quarterly report, 10-Q: the app had not read its text.",
  );
  expect(shown).toContain("1 passage of the reports was not given to the models");
  const old = <FileText page={page} file={{ ...file, newer_reports: true }} />;
  expect(words(old)).toContain("A newer report is there.");
});

test("the button says what it does and what it can cost", () => {
  expect(words(<Writing page={page} />)).toMatch(/Write the file.*costs \$0\.50 at most/);
  expect(words(<Writing page={{ ...page, file }} />)).toContain("Write it again");
  expect(words(<Writing page={page} failed />)).toContain("It was not started.");
});

test("a run that stopped says why, what it cost, and that the last file stays", () => {
  const stopped = words(<Writing page={{ ...page, file, run }} />);
  expect(stopped).toMatch(/stopped\. The limit is used up\. Going on pays for no/);
  expect(stopped).toContain("The last good file stays.");
  expect(stopped).toContain("So far it cost $0.05");
  expect(stopped).toContain("Go on with the file");
  const cut = { ...run, state: "interrupted" as const, why: null };
  expect(words(<Writing page={{ ...page, run: cut }} />)).toContain(
    "was interrupted. The app stopped in the middle of it.",
  );
});

test("while it is written there is no button", () => {
  const running = { ...run, state: "running" as const, why: null };
  const shown = html(<Writing page={{ ...page, run: running }} />);
  expect(shown).toContain("Step 3 of 6, reading the reports");
  expect(shown).not.toContain("<button");
  expect(progress({ ...run, steps: null })).toBe("Starting");
  expect(progress({ ...run, steps_done: 5, doing: "writing" })).toBe(
    "Step 6 of 6, writing",
  );
  expect(progress({ ...run, steps: 30, steps_done: 8, doing: "checking" })).toBe(
    "Step 9 of 30, checking the facts",
  );
});

test("a company that can have no file says why, without a button", () => {
  const shown = html(<FilePanel page={{ ...page, why_not: "It files no reports." }} />);
  expect(shown).toContain("It files no reports.");
  expect(shown).not.toContain("<button");
});

const finding: Finding = {
  section: "business",
  text: "It sells <u>all</u> telephones.",
  finding: "partly",
  why: "It says <i>some</i>.",
  quotes: ["sells some telephones"],
  rewritten: "It sells telephones everywhere.",
  second: "not_supported",
  second_why: "Nothing about where.",
  sources: [],
};

test("a file that no checker read never says that it was checked", () => {
  const old = { ...file, checker: null };
  const shown = words(<FileText page={page} file={old} />);
  expect(shown).toContain("Not fact-checked.");
  expect(shown).not.toMatch(/Fact-checked by AI|checked with|before that/);
  expect(words(<FilePanel page={{ ...page, file: old }} />)).toContain(
    ", not fact-checked",
  );
  expect(words(<FilePanel page={{ ...page, file }} />)).toMatch(/, fact-checked/);
});

test("what was corrected and taken out is shown with the reason, as text only", () => {
  const changed = {
    ...sold,
    text: "It sells some telephones.",
    corrected: { ...finding, second: null },
  };
  const byCode = {
    ...sold,
    text: "Sales were USD 1 million.",
    checked_by: "code" as const,
  };
  const all: typeof file = {
    ...file,
    sections: [{ name: "business", sentences: [sold, changed, byCode] }],
    removed: [finding, { ...finding, text: "Other.", rewritten: null, second: null }],
  };
  const shown = words(<FileText page={page} file={all} />);
  expect(shown).toContain(
    "compared 4 sentences with the passages behind them. 1 stood as written. The analyst had one try to correct what did not stand: 1 was corrected, and 2 were taken out.",
  );
  expect(shown).toContain("1 sentence with only our own figures was checked by code.");
  expect(shown).toContain("Corrected after the check");
  expect(shown).toContain("Only partly in its source. The checker: It says");
  expect(shown).toContain("The words that decided: sells some telephones");
  expect(shown).toMatch(
    /Written again as It sells telephones everywhere\. Taken out: not in its source\. The checker: Nothing about where\./,
  );
  expect(shown).toContain("The analyst had one try to correct it, and left it out.");
  const raw = html(<FileText page={page} file={all} />);
  expect(raw).toContain("&lt;u&gt;all&lt;/u&gt;");
  expect(raw).not.toMatch(/<[ui]>/);
});
